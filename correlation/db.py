import json
import os
import sqlite3
import threading

DB_PATH = os.getenv("DB_PATH", "/app/data/incidents.db")
_lock = threading.Lock()


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _lock, _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id TEXT PRIMARY KEY,
                status TEXT,
                instance TEXT,
                root_cause TEXT,
                created_at TEXT,
                resolved_at TEXT,
                last_seen TEXT,
                last_seen_ts REAL,
                alerts_json TEXT,
                remediation_json TEXT
            )
        """)


def save_incident(inc: dict):
    with _lock, _conn() as c:
        c.execute("""
            INSERT INTO incidents (id,status,instance,root_cause,created_at,resolved_at,last_seen,last_seen_ts,alerts_json,remediation_json)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                status=excluded.status,
                resolved_at=excluded.resolved_at,
                last_seen=excluded.last_seen,
                last_seen_ts=excluded.last_seen_ts,
                alerts_json=excluded.alerts_json,
                remediation_json=excluded.remediation_json
        """, (
            inc["id"], inc["status"], inc["instance"], inc["root_cause"],
            inc["created_at"], inc.get("resolved_at"),
            inc["last_seen"], inc["last_seen_ts"],
            json.dumps(inc.get("alerts", [])),
            json.dumps(inc.get("remediation", [])),
        ))


def delete_incident(inc_id: str):
    with _lock, _conn() as c:
        c.execute("DELETE FROM incidents WHERE id = ?", (inc_id,))


def load_incidents() -> dict:
    out = {}
    with _lock, _conn() as c:
        for r in c.execute("SELECT * FROM incidents ORDER BY created_at DESC"):
            out[r["id"]] = {
                "id": r["id"],
                "status": r["status"],
                "instance": r["instance"],
                "root_cause": r["root_cause"],
                "created_at": r["created_at"],
                "resolved_at": r["resolved_at"],
                "last_seen": r["last_seen"],
                "last_seen_ts": r["last_seen_ts"],
                "alerts": json.loads(r["alerts_json"] or "[]"),
                "remediation": json.loads(r["remediation_json"] or "[]"),
            }
    return out
