import logging
import os
import time
from datetime import datetime

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("ui")

PROM = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")
AM = os.getenv("ALERTMANAGER_URL", "http://alertmanager:9093")
CORR = os.getenv("CORRELATION_URL", "http://correlation:9095")

app = FastAPI(title="AIOps UI", version="0.2.0")
app.mount("/static", StaticFiles(directory="/app/static"), name="static")


@app.get("/")
def index():
    return FileResponse("/app/static/index.html")


@app.get("/api/incidents")
async def incidents(status: str | None = None):
    async with httpx.AsyncClient(timeout=5.0) as c:
        params = {"status": status} if status else None
        r = await c.get(f"{CORR}/incidents", params=params)
        r.raise_for_status()
        return r.json()


@app.post("/api/incidents/clear-resolved")
async def clear_resolved():
    async with httpx.AsyncClient(timeout=5.0) as c:
        r = await c.delete(f"{CORR}/incidents")
        r.raise_for_status()
        return r.json()


@app.post("/api/incidents/{inc_id}/resolve")
async def resolve_inc(inc_id: str):
    async with httpx.AsyncClient(timeout=5.0) as c:
        r = await c.post(f"{CORR}/incidents/{inc_id}/resolve")
        r.raise_for_status()
        return r.json()


@app.delete("/api/incidents/{inc_id}")
async def delete_inc(inc_id: str):
    async with httpx.AsyncClient(timeout=5.0) as c:
        r = await c.delete(f"{CORR}/incidents/{inc_id}")
        r.raise_for_status()
        return r.json()


@app.get("/api/alerts")
async def alerts():
    async with httpx.AsyncClient(timeout=5.0) as c:
        r = await c.get(f"{AM}/api/v2/alerts")
        r.raise_for_status()
        return r.json()


@app.get("/api/targets")
async def targets():
    async with httpx.AsyncClient(timeout=5.0) as c:
        r = await c.get(f"{PROM}/api/v1/targets")
        r.raise_for_status()
        data = r.json()["data"]["activeTargets"]
    return {
        "targets": [
            {
                "health": t.get("health"),
                "scrapeUrl": t.get("scrapeUrl"),
                "labels": t.get("labels", {}),
            }
            for t in data
        ]
    }


@app.get("/api/metrics/series")
async def series(expr: str, minutes: int = 360, step: int = 60):
    end = int(time.time())
    start = end - minutes * 60
    async with httpx.AsyncClient(timeout=8.0) as c:
        r = await c.get(
            f"{PROM}/api/v1/query_range",
            params={"query": expr, "start": start, "end": end, "step": step},
        )
        r.raise_for_status()
        data = r.json()["data"]["result"]
    if not data:
        return {"points": []}
    pts = [{"t": int(v[0]), "v": float(v[1])} for v in data[0]["values"]]
    return {"points": pts, "metric": data[0]["metric"]}


@app.get("/api/summary")
async def summary():
    async with httpx.AsyncClient(timeout=5.0) as c:
        targets_resp = await c.get(f"{PROM}/api/v1/targets")
        am_alerts = (await c.get(f"{AM}/api/v2/alerts")).json()
        incidents = (await c.get(f"{CORR}/incidents")).json()

    targets = targets_resp.json()["data"]["activeTargets"]

    up = sum(1 for t in targets if t["health"] == "up")
    total = len(targets)
    firing = [a for a in am_alerts if a.get("status", {}).get("state") == "firing"]
    pending = [a for a in am_alerts if a.get("status", {}).get("state") == "pending"]

    inc_list = incidents.get("incidents", [])
    open_inc = [i for i in inc_list if i["status"] == "open"]
    resolved_inc = [i for i in inc_list if i["status"] == "resolved"]

    mttr_s = None
    if resolved_inc:
        deltas = []
        for i in resolved_inc:
            try:
                a = datetime.fromisoformat(i["created_at"])
                b = datetime.fromisoformat(i["resolved_at"])
                deltas.append((b - a).total_seconds())
            except Exception:
                pass
        if deltas:
            mttr_s = sum(deltas) / len(deltas)

    healed = [i for i in inc_list if i.get("remediation")]
    auto_rate = (len(healed) / len(inc_list) * 100) if inc_list else 0.0

    return {
        "targets_up": up,
        "targets_total": total,
        "alerts_firing": len(firing),
        "alerts_pending": len(pending),
        "incidents_open": len(open_inc),
        "incidents_resolved": len(resolved_inc),
        "incidents_total": len(inc_list),
        "auto_resolved_pct": round(auto_rate, 1),
        "mttr_minutes": round(mttr_s / 60, 2) if mttr_s else None,
        "uptime_pct": round(up / total * 100, 2) if total else 0.0,
    }


class ChatReq(BaseModel):
    message: str


@app.post("/api/chat")
async def chat(req: ChatReq):
    msg = (req.message or "").strip().lower()
    async with httpx.AsyncClient(timeout=5.0) as c:
        if any(k in msg for k in ("incident", "what's on fire", "what is on fire", "show alerts")):
            r = await c.get(f"{CORR}/incidents")
            data = r.json()
            inc = data.get("incidents", [])
            if not inc:
                return {"reply": "No incidents are currently tracked. Systems are quiet."}
            lines = [
                f"- {i['instance']} · root cause: {i['root_cause']} · {len(i['alerts'])} alerts · {i['status']}"
                for i in inc[:5]
            ]
            return {"reply": f"There are {len(inc)} incidents:\n" + "\n".join(lines)}

        if "health" in msg or "status" in msg:
            s = await summary()
            return {
                "reply": (
                    f"Targets up: {s['targets_up']}/{s['targets_total']} ({s['uptime_pct']}%). "
                    f"Firing alerts: {s['alerts_firing']}. Open incidents: {s['incidents_open']}. "
                    f"Auto-remediated share: {s['auto_resolved_pct']}%."
                )
            }

        if "disk" in msg and ("run" in msg or "report" in msg or "check" in msg):
            alert = [{
                "labels": {
                    "alertname": "DiskAlmostFull",
                    "instance": "ui-request",
                    "severity": "critical",
                },
                "annotations": {"summary": "Disk report requested from UI chat"},
            }]
            await c.post(f"{AM}/api/v2/alerts", json=alert)
            return {
                "reply": "Fired a synthetic DiskAlmostFull on instance 'ui-request'. "
                         "Watch /api/incidents — the report-disk runbook will attach its output."
            }

        if "clear" in msg and "incident" in msg:
            r = await c.delete(f"{CORR}/incidents")
            return {"reply": f"Cleared resolved incidents: {r.json()}"}

        if "scale" in msg or "rotate" in msg or "restart" in msg:
            return {
                "reply": "No runbook is configured for that action. "
                         "Available: DiskAlmostFull (report-disk), HighCPUUsage (top-cpu, dry-run), "
                         "HighMemoryUsage (top-mem, dry-run)."
            }

        return {
            "reply": "I can: show incidents, give a health summary, or run a disk report. "
                     "Try 'show incidents' or 'run disk report'."
        }
