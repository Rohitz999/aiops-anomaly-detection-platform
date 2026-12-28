import logging
import subprocess
import threading
import time

logger = logging.getLogger("remediation")

_lock = threading.Lock()
_last_run: dict[str, float] = {}
_actions_this_hour: list[float] = []


def _within_rate_limit(max_per_hour: int) -> bool:
    now = time.time()
    _actions_this_hour[:] = [t for t in _actions_this_hour if now - t < 3600]
    return len(_actions_this_hour) < max_per_hour


def _cooldown_ok(name: str, cooldown_s: int) -> bool:
    last = _last_run.get(name)
    return last is None or (time.time() - last) >= cooldown_s


def run_remediation(root_cause: str, incident_id: str, cfg: dict) -> list[dict]:
    """Execute (or dry-run) the runbook for root_cause. Returns action results."""
    rb_cfg = cfg.get("runbooks", {})
    rules = rb_cfg.get("rules", {})
    if root_cause not in rules:
        logger.info("no runbook for root_cause=%s", root_cause)
        return []

    rb = rules[root_cause]
    global_dry = rb_cfg.get("dry_run", True)
    dry_run = rb.get("dry_run", global_dry)
    cooldown = rb.get("cooldown_s", rb_cfg.get("defaults", {}).get("cooldown_s", 900))
    max_per_hour = rb_cfg.get("max_actions_per_hour", 5)

    results = []
    with _lock:
        if not _cooldown_ok(root_cause, cooldown):
            logger.warning("runbook=%s in cooldown; skipping", root_cause)
            return [{"skipped": "cooldown"}]
        if not _within_rate_limit(max_per_hour):
            logger.warning("rate limit hit; skipping runbook=%s", root_cause)
            return [{"skipped": "rate_limit"}]
        _last_run[root_cause] = time.time()
        _actions_this_hour.append(time.time())

    for action in rb.get("actions", []):
        name = action.get("name", "unnamed")
        cmd = action.get("cmd", [])
        timeout = action.get("timeout_s", 30)
        if dry_run:
            logger.info("DRY-RUN incident=%s action=%s cmd=%s", incident_id, name, cmd)
            results.append({"action": name, "dry_run": True, "cmd": cmd})
            continue
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )
            logger.info(
                "EXEC incident=%s action=%s rc=%d stdout=%r stderr=%r",
                incident_id, name, proc.returncode,
                proc.stdout[-500:], proc.stderr[-500:],
            )
            results.append({
                "action": name,
                "dry_run": False,
                "rc": proc.returncode,
                "stdout": proc.stdout[-1000:],
                "stderr": proc.stderr[-1000:],
            })
        except subprocess.TimeoutExpired:
            logger.error("EXEC timeout incident=%s action=%s", incident_id, name)
            results.append({"action": name, "dry_run": False, "error": "timeout"})
        except Exception as e:
            logger.error("EXEC error incident=%s action=%s err=%s", incident_id, name, e)
            results.append({"action": name, "dry_run": False, "error": str(e)})
    return results
