"""Durable application state (SQLite): consultations, dossiers, clinician decisions and an
immutable, hash-chained audit log.

Each audit event stores ``sha256(prev_hash + canonical_json(event))``; ``verify_chain``
recomputes the chain, so any edit/deletion of history is detectable. (Production: same
schema on PostgreSQL, plus WORM storage for the log.)
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from ayurvaidya.config import get_settings

_LOCK = threading.RLock()
_READY = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS av_consultations (
  id TEXT PRIMARY KEY, user_id TEXT, session_id TEXT, run_id TEXT,
  status TEXT, step TEXT, progress TEXT DEFAULT '[]',
  intake TEXT, pending TEXT, result TEXT, error TEXT, case_json TEXT,
  created_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS av_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, consult_id TEXT, decision TEXT,
  clinician TEXT, note TEXT, edits TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS av_audit (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, consult_id TEXT, event TEXT,
  actor TEXT, payload TEXT, prev_hash TEXT, hash TEXT
);
CREATE INDEX IF NOT EXISTS av_audit_consult ON av_audit(consult_id);
"""


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    global _READY
    path = get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        c = sqlite3.connect(path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        if not _READY:
            c.executescript(SCHEMA)
            _READY = True
        try:
            yield c
            c.commit()
        finally:
            c.close()


def _j(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str, sort_keys=True)


# ------------------------------------------------------------------ consultations
def new_consultation(user_id: str, intake: dict) -> str:
    cid = "c_" + uuid.uuid4().hex[:12]
    now = time.time()
    with _conn() as c:
        c.execute(
            "INSERT INTO av_consultations(id,user_id,status,step,intake,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (cid, user_id, "created", "queued", _j(intake), now, now),
        )
    return cid


def update_consultation(cid: str, **fields: Any) -> None:
    if not fields:
        return
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k}=?")
        vals.append(v if isinstance(v, (str, int, float, type(None))) else _j(v))
    cols.append("updated_at=?")
    vals.append(time.time())
    with _conn() as c:
        c.execute(f"UPDATE av_consultations SET {', '.join(cols)} WHERE id=?", (*vals, cid))


def add_progress(cid: str, step: str, state: str) -> None:
    with _conn() as c:
        row = c.execute("SELECT progress FROM av_consultations WHERE id=?", (cid,)).fetchone()
        prog = json.loads(row["progress"] or "[]") if row else []
        prog.append({"step": step, "state": state, "t": time.time()})
        c.execute("UPDATE av_consultations SET progress=?, step=?, updated_at=? WHERE id=?", (_j(prog), step, time.time(), cid))


def _row(r: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if r is None:
        return None
    d = dict(r)
    for k in ("progress", "intake", "pending", "result", "case_json"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, ValueError):
                pass
    return d


def save_case(cid: str, case: dict) -> None:
    update_consultation(cid, case_json=_j({k: v for k, v in case.items()}))


def load_case(cid: str) -> dict:
    with _conn() as c:
        r = c.execute("SELECT case_json FROM av_consultations WHERE id=?", (cid,)).fetchone()
    return json.loads(r["case_json"]) if r and r["case_json"] else {}


def get_consultation(cid: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        return _row(c.execute("SELECT * FROM av_consultations WHERE id=?", (cid,)).fetchone())


def list_consultations(user_id: Optional[str] = None, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    q, args = "SELECT * FROM av_consultations WHERE 1=1", []
    if user_id:
        q += " AND user_id=?"
        args.append(user_id)
    if status:
        q += " AND status=?"
        args.append(status)
    q += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    with _conn() as c:
        return [_row(r) for r in c.execute(q, args).fetchall()]  # type: ignore[misc]


# ------------------------------------------------------------------ clinician decisions
def record_decision(consult_id: str, decision: str, clinician: str, note: str = "", edits: Optional[dict] = None) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO av_decisions(consult_id,decision,clinician,note,edits,created_at) VALUES(?,?,?,?,?,?)",
            (consult_id, decision, clinician, note, _j(edits) if edits else None, time.time()),
        )


def latest_decision(consult_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        r = c.execute("SELECT * FROM av_decisions WHERE consult_id=? ORDER BY id DESC LIMIT 1", (consult_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["edits"] = json.loads(d["edits"]) if d.get("edits") else None
    return d


# ------------------------------------------------------------------ immutable audit chain
def audit(consult_id: str, event: str, actor: str = "system", payload: Optional[dict] = None) -> str:
    payload = payload or {}
    with _conn() as c:
        last = c.execute("SELECT hash FROM av_audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else "GENESIS"
        ts = time.time()
        body = _j({"ts": ts, "consult_id": consult_id, "event": event, "actor": actor, "payload": payload})
        h = hashlib.sha256((prev + body).encode()).hexdigest()
        c.execute(
            "INSERT INTO av_audit(ts,consult_id,event,actor,payload,prev_hash,hash) VALUES(?,?,?,?,?,?,?)",
            (ts, consult_id, event, actor, _j(payload), prev, h),
        )
    return h


def audit_trail(consult_id: Optional[str] = None, limit: int = 500) -> List[Dict[str, Any]]:
    q, args = "SELECT * FROM av_audit", []
    if consult_id:
        q += " WHERE consult_id=?"
        args.append(consult_id)
    q += " ORDER BY seq DESC LIMIT ?"
    args.append(limit)
    with _conn() as c:
        rows = [dict(r) for r in c.execute(q, args).fetchall()]
    for r in rows:
        r["payload"] = json.loads(r["payload"])
    return rows


def verify_chain() -> Dict[str, Any]:
    """Recompute the whole chain. ``ok`` is False if any event was altered or removed."""
    with _conn() as c:
        rows = c.execute("SELECT * FROM av_audit ORDER BY seq ASC").fetchall()
    prev = "GENESIS"
    for r in rows:
        body = _j({"ts": r["ts"], "consult_id": r["consult_id"], "event": r["event"], "actor": r["actor"], "payload": json.loads(r["payload"])})
        if r["prev_hash"] != prev or hashlib.sha256((prev + body).encode()).hexdigest() != r["hash"]:
            return {"ok": False, "broken_at_seq": r["seq"], "events": len(rows)}
        prev = r["hash"]
    return {"ok": True, "events": len(rows), "head": prev}
