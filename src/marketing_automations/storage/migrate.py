"""Schema migrations: PRAGMA user_version plus ordered SQL scripts (no ORM, ADR 0002 #8)."""

import re
import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def _scripts() -> list[tuple[int, Path]]:
    found = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        m = _NAME.match(path.name)
        if m:
            found.append((int(m.group(1)), path))
    return sorted(found)


def migrate(conn: sqlite3.Connection, scripts: list[tuple[int, Path]] | None = None) -> int:
    """Apply every script newer than the DB's user_version. Returns the new version."""
    scripts = _scripts() if scripts is None else scripts
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, path in scripts:
        if version <= current:
            continue
        conn.executescript("BEGIN;\n" + path.read_text(encoding="utf-8") + f"\nPRAGMA user_version = {version};\nCOMMIT;")
        current = version
    return current
