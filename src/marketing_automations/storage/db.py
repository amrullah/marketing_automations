"""SQLite run history (stdlib sqlite3, small repository, no ORM — see ADR 0001 #6)."""

import json
from contextlib import closing
from dataclasses import dataclass

from .database import Database


@dataclass(frozen=True)
class VariationRecord:
    idx: int
    values: dict[str, str]  # template field values for this variation
    status: str  # "passed" | "failed"
    issues: list[str]
    image: str | None  # media-relative URI, e.g. runs/<run_id>/variation_1.png


@dataclass(frozen=True)
class RunRecord:
    id: str
    client: str  # brand id
    template_id: str
    revision_id: str  # the published template revision used
    status: str  # "passed" | "partial" | "failed"
    product_image: str | None  # media-relative URI
    created_at: str
    variations: list[VariationRecord]
    brand_revision_id: str | None = None  # None for runs made before brands had revisions ("unknown")
    creative_revision_id: str | None = None  # the draft revision this came from; None for older runs


class RunRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def save(self, run: RunRecord) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO runs (id, client, template, template_id, revision_id, brand_revision_id, status,"
                " product_image, created_at, creative_revision_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run.id, run.client, run.template_id, run.template_id, run.revision_id, run.brand_revision_id,
                 run.status, run.product_image or "", run.created_at, run.creative_revision_id),
            )
            conn.executemany(
                "INSERT INTO variations (run_id, idx, values_json, status, issues, image) VALUES (?, ?, ?, ?, ?, ?)",
                [(run.id, v.idx, json.dumps(v.values), v.status, json.dumps(v.issues), v.image)
                 for v in run.variations],
            )

    def get(self, run_id: str) -> RunRecord | None:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return None if row is None else self._hydrate(conn, row)

    def list(self, limit: int = 20) -> "list[RunRecord]":
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._hydrate(conn, r) for r in rows]

    @staticmethod
    def _hydrate(conn, row) -> RunRecord:
        vrows = conn.execute("SELECT * FROM variations WHERE run_id = ? ORDER BY idx", (row["id"],)).fetchall()
        return RunRecord(
            id=row["id"], client=row["client"], template_id=row["template_id"] or row["template"],
            revision_id=row["revision_id"] or "", status=row["status"],
            product_image=row["product_image"] or None, created_at=row["created_at"],
            variations=[
                VariationRecord(v["idx"], json.loads(v["values_json"]), v["status"], json.loads(v["issues"]), v["image"])
                for v in vrows
            ],
            brand_revision_id=row["brand_revision_id"], creative_revision_id=row["creative_revision_id"],
        )
