"""Shared SQLite connection helper. Migrations run on open (see migrate.py)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .migrate import migrate


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn:
            migrate(conn)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
