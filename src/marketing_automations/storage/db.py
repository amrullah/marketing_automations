"""SQLite run history (stdlib sqlite3, small repository, no ORM — see ADR 0001 #6)."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    client TEXT NOT NULL,
    template TEXT NOT NULL,
    status TEXT NOT NULL,
    product_image TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS variations (
    run_id TEXT NOT NULL REFERENCES runs(id),
    idx INTEGER NOT NULL,
    headline TEXT NOT NULL,
    offer TEXT NOT NULL,
    cta TEXT NOT NULL,
    status TEXT NOT NULL,
    issues TEXT NOT NULL,
    image TEXT,
    PRIMARY KEY (run_id, idx)
);
"""


@dataclass(frozen=True)
class VariationRecord:
    idx: int
    headline: str
    offer: str
    cta: str
    status: str  # "passed" | "failed"
    issues: list[str]
    image: str | None  # filename inside the run folder


@dataclass(frozen=True)
class RunRecord:
    id: str
    client: str
    template: str
    status: str  # "passed" | "partial" | "failed"
    product_image: str  # filename inside the run folder
    created_at: str
    variations: list[VariationRecord]


class RunRepository:
    def __init__(self, db_path: Path) -> None:
        self._path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def save(self, run: RunRecord) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO runs (id, client, template, status, product_image, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (run.id, run.client, run.template, run.status, run.product_image, run.created_at),
            )
            conn.executemany(
                "INSERT INTO variations (run_id, idx, headline, offer, cta, status, issues, image) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (run.id, v.idx, v.headline, v.offer, v.cta, v.status, json.dumps(v.issues), v.image)
                    for v in run.variations
                ],
            )

    def get(self, run_id: str) -> RunRecord | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            return self._hydrate(conn, row)

    def list(self, limit: int = 20) -> list[RunRecord]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._hydrate(conn, r) for r in rows]

    @staticmethod
    def _hydrate(conn: sqlite3.Connection, row: sqlite3.Row) -> RunRecord:
        vrows = conn.execute(
            "SELECT * FROM variations WHERE run_id = ? ORDER BY idx", (row["id"],)
        ).fetchall()
        variations = [
            VariationRecord(
                idx=v["idx"],
                headline=v["headline"],
                offer=v["offer"],
                cta=v["cta"],
                status=v["status"],
                issues=json.loads(v["issues"]),
                image=v["image"],
            )
            for v in vrows
        ]
        return RunRecord(
            id=row["id"],
            client=row["client"],
            template=row["template"],
            status=row["status"],
            product_image=row["product_image"],
            created_at=row["created_at"],
            variations=variations,
        )
