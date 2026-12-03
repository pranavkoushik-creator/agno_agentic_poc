"""Per-consultation working memory shared by workflow steps and agent tools.

Agno passes a ``RunContext`` into every tool and function step. We key a small,
thread-safe in-process dict by the consultation id so the intake, the retrieval
registry (for citation verification) and the Gate-2 audit are visible to all steps and
to team members' tools alike. The id travels in ``dependencies['consult_id']`` and,
as a fallback, in ``session_state['consult_id']``.

(Durable state — consultations, audit events, dossiers — lives in ``store.py``.)
"""
from __future__ import annotations

import threading
from typing import Any, Dict

_LOCK = threading.RLock()
_CASES: Dict[str, Dict[str, Any]] = {}


def consult_id_of(rc: Any) -> str:
    deps = getattr(rc, "dependencies", None) or {}
    st = getattr(rc, "session_state", None) or {}
    md = getattr(rc, "metadata", None) or {}
    return str(deps.get("consult_id") or st.get("consult_id") or md.get("consult_id") or getattr(rc, "session_id", None) or "default")


def case(cid: str) -> Dict[str, Any]:
    with _LOCK:
        return _CASES.setdefault(cid, {})


def case_for(rc: Any) -> Dict[str, Any]:
    return case(consult_id_of(rc))


def drop(cid: str) -> None:
    with _LOCK:
        _CASES.pop(cid, None)
