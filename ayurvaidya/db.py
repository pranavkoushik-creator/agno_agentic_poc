"""Single shared persistence layer (Agno SqliteDb).

Swap for ``agno.db.postgres.PostgresDb`` in production — the proposal's PostgreSQL
option — by changing only this module.
"""
from __future__ import annotations

from functools import lru_cache

from agno.db.sqlite import SqliteDb

from ayurvaidya.config import get_settings


@lru_cache(maxsize=1)
def get_db() -> SqliteDb:
    path = get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteDb(db_file=str(path), id="ayurvaidya-db")
