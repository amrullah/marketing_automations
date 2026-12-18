"""Owner-editable app settings: key to JSON (ADR 0005 #3)."""

import json
from contextlib import closing
from datetime import datetime, timezone

from .database import Database


class AppSettingsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, key: str) -> dict | None:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?", (key,)).fetchone()
        return None if row is None else json.loads(row["value_json"])

    def set(self, key: str, value: dict) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO app_settings (key, value_json, updated_at) VALUES (?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
                (key, json.dumps(value), datetime.now(timezone.utc).isoformat()))
