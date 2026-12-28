import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone

import yaml
from fastapi import FastAPI, Request
from remediation import run_remediation
import db

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("correlation")

CONFIG_PATH = os.getenv("CONFIG_PATH", "/app/config.yaml")

with open(CONFIG_PATH) as f:
    CFG = yaml.safe_load(f) or {}

DEPS = CFG.get("dependencies", {})
CORR = CFG.get("correlation", {})
WINDOW_S = int(CORR.get("window_s", 300))
RULES = CORR.get("rules", [])
SEV_RANK = CFG.get("severity_rank", {"critical": 4, "warning": 3, "info": 2})
INHIBIT = CFG.get("inhibit", [])

app = FastAPI(title="AIOps Correlation Service", version="0.3.0")

db.init_db()
_lock = threading.Lock()
_incidents: dict[str, dict] = db.load_incidents()
_fp_to_incident: dict[str, str] = {}
for inc_id, inc in _incidents.items():
    for a in inc.get("alerts", []):
        if a.get("fingerprint"):
            _fp_to_incident[a["fingerprint"]] = inc_id


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _severity_rank(sev: str | None) -> int:
    return SEV_RANK.get((sev or "info").lower(), 0)


def _instance_of(alert: dict) -> str:
    labels = alert.get("labels", {})
    return labels.get("instance") or labels.get("job") or "unknown"


def _alertname(alert: dict) -> str:
    return alert.get("labels", {}).get("alertname", "unknown")


def _fingerprint(alert: dict) -> str:
    fp = alert.get("fingerprint")
    if fp:
        return fp
    labels = alert.get("labels", {})
    return "|".join(f"{k}={v}" for k, v in sorted(labels.items()))


def _rule_for(alertname: str) -> dict | None:
    for r in RULES:
        if alertname in r.get("alerts", []):
            return r
    return None


def _merge_target(alertname: str, instance: str) -> str | None:
    rule = _rule_for(alertname)
    if not rule:
        return None
    allowed = set(rule.get("alerts", []))
    same_instance = rule.get("same_instance", True)
    now = time.time()
    for inc_id, inc in _incidents.items():
        if inc["status"] != "open":
            continue
        if now - inc["last_seen_ts"] > WINDOW_S:
            continue
        if same_instance and inc["instance"] != instance:
            continue
        inc_alerts = set(a["alertname"] for a in inc["alerts"])
        if inc_alerts & allowed:
            return inc_id
    return None


def _root_cause(inc: dict) -> str:
    names = [a["alertname"] for a in inc["alerts"]]
    for rule in RULES:
        if set(names) & set(rule.get("alerts", [])):
            prio = rule.get("root_cause_priority", [])
            for candidate in prio:
                if candidate in names:
                    return candidate

    def key(a):
        return (-_severity_rank(a["severity"]), a["first_seen"])

    return sorted(inc["alerts"], key=key)[0]["alertname"]


def _inhibited(alertname: str, instance: str, severity: str) -> bool:
    for rule in INHIBIT:
        if not rule.get("same_instance", True):
            continue
        if _severity_rank(severity) > _severity_rank(rule["source_severity"]):
            continue
        for inc in _incidents.values():
            if inc["status"] != "open" or inc["instance"] != instance:
                continue
            for a in inc["alerts"]:
                if _severity_rank(a["severity"]) >= _severity_rank(rule["source_severity"]):
                    if a["alertname"] != alertname:
                        return True
    return False


def _upsert(alert: dict) -> tuple[str, str]:
    alertname = _alertname(alert)
    instance = _instance_of(alert)
    severity = (alert.get("labels", {}).get("severity") or "info").lower()
    fp = _fingerprint(alert)
    state = alert.get("status", "firing")

    with _lock:
        if state == "resolved":
            inc_id = _fp_to_incident.get(fp)
            if not inc_id or inc_id not in _incidents:
                return ("", "ignored")
            inc = _incidents[inc_id]
            inc["alerts"] = [a for a in inc["alerts"] if a["fingerprint"] != fp]
            if not inc["alerts"]:
                inc["status"] = "resolved"
                inc["resolved_at"] = _now()
            db.save_incident(inc)
            return (inc_id, "updated")

        if _inhibited(alertname, instance, severity):
            return ("", "ignored")

        inc_id = _fp_to_incident.get(fp)
        if inc_id and inc_id in _incidents:
            inc = _incidents[inc_id]
            for a in inc["alerts"]:
                if a["fingerprint"] == fp:
                    a["last_seen"] = _now()
                    a["severity"] = severity
                    break
            inc["last_seen"] = _now()
            inc["last_seen_ts"] = time.time()
            db.save_incident(inc)
            return (inc_id, "updated")

        merge_id = _merge_target(alertname, instance)
        if merge_id:
            inc = _incidents[merge_id]
            inc["alerts"].append({
                "alertname": alertname,
                "fingerprint": fp,
                "severity": severity,
                "first_seen": _now(),
                "last_seen": _now(),
                "summary": alert.get("annotations", {}).get("summary", ""),
            })
            inc["last_seen"] = _now()
            inc["last_seen_ts"] = time.time()
            inc["root_cause"] = _root_cause(inc)
            _fp_to_incident[fp] = merge_id
            db.save_incident(inc)
            return (merge_id, "merged")

        new_id = str(uuid.uuid4())
        _incidents[new_id] = {
            "id": new_id,
            "status": "open",
            "instance": instance,
            "created_at": _now(),
            "last_seen": _now(),
            "last_seen_ts": time.time(),
            "root_cause": alertname,
            "alerts": [{
                "alertname": alertname,
                "fingerprint": fp,
                "severity": severity,
                "first_seen": _now(),
                "last_seen": _now(),
                "summary": alert.get("annotations", {}).get("summary", ""),
            }],
            "remediation": [],
        }
        _fp_to_incident[fp] = new_id
        remediation_results = run_remediation(alertname, new_id, CFG)
        _incidents[new_id]["remediation"] = remediation_results
        db.save_incident(_incidents[new_id])
        return (new_id, "created")


@app.get("/health")
def health():
    return {"status": "ok", "incidents_tracked": len(_incidents)}


@app.get("/incidents")
def list_incidents(status: str | None = None):
    items = list(_incidents.values())
    if status:
        items = [i for i in items if i["status"] == status]
    return {"count": len(items), "incidents": items}


@app.get("/incidents/{inc_id}")
def get_incident(inc_id: str):
    return _incidents.get(inc_id, {"error": "not found"})


@app.post("/incidents/{inc_id}/resolve")
def resolve_incident(inc_id: str):
    with _lock:
        inc = _incidents.get(inc_id)
        if not inc:
            return {"error": "not found"}
        inc["status"] = "resolved"
        inc["resolved_at"] = _now()
        inc["alerts"] = []
        for fp, mapped in list(_fp_to_incident.items()):
            if mapped == inc_id:
                _fp_to_incident.pop(fp, None)
        db.save_incident(inc)
        return {"status": "resolved", "id": inc_id}


@app.delete("/incidents/{inc_id}")
def delete_incident(inc_id: str):
    with _lock:
        inc = _incidents.pop(inc_id, None)
        if not inc:
            return {"error": "not found"}
        for fp, mapped in list(_fp_to_incident.items()):
            if mapped == inc_id:
                _fp_to_incident.pop(fp, None)
        db.delete_incident(inc_id)
        return {"status": "deleted", "id": inc_id}


@app.delete("/incidents")
def delete_resolved():
    with _lock:
        to_del = [inc_id for inc_id, inc in _incidents.items() if inc["status"] == "resolved"]
        for inc_id in to_del:
            _incidents.pop(inc_id, None)
            for fp, mapped in list(_fp_to_incident.items()):
                if mapped == inc_id:
                    _fp_to_incident.pop(fp, None)
            db.delete_incident(inc_id)
    return {"deleted": len(to_del)}


@app.post("/webhook")
async def webhook(request: Request):
    payload = await request.json()
    alerts = payload.get("alerts", [])
    status = payload.get("status", "unknown")
    logger.info("received webhook status=%s alerts=%d", status, len(alerts))

    results = []
    for a in alerts:
        inc_id, action = _upsert(a)
        results.append({
            "alertname": _alertname(a),
            "instance": _instance_of(a),
            "action": action,
            "incident_id": inc_id or None,
        })
        logger.info(
            "alert=%s instance=%s severity=%s -> action=%s incident=%s",
            _alertname(a),
            _instance_of(a),
            a.get("labels", {}).get("severity"),
            action,
            inc_id or "-",
        )
    return {"received": len(alerts), "status": status, "results": results}
