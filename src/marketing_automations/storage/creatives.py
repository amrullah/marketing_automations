"""Draft creatives: an immutable revision tree with a moving head, like templates (ADR 0004 #2, #4, #5)."""

from __future__ import annotations

import json
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from .database import Database


class CreativeError(Exception):
    pass


class CreativeNotFound(CreativeError):
    pass


class CreativeClosed(CreativeError):
    """A generated (or archived) draft is read-only."""


class NothingToUndo(CreativeError):
    pass


class NothingToRedo(CreativeError):
    pass


@dataclass(frozen=True)
class Creative:
    id: str
    brand_id: str
    template_id: str
    status: str
    head_revision_id: str
    copied_from_id: str | None
    run_id: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CreativeRevision:
    id: str
    creative_id: str
    parent_id: str | None
    source: str
    values: dict[str, str]
    product_image_uri: str | None
    note: str
    created_at: str


@dataclass(frozen=True)
class Review:
    id: str
    creative_id: str
    creative_revision_id: str
    ai_call_id: int | None
    status: str
    result: dict
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _creative(row) -> Creative:
    return Creative(row["id"], row["brand_id"], row["template_id"], row["status"], row["head_revision_id"],
                    row["copied_from_id"], row["run_id"], row["created_at"], row["updated_at"])


def _revision(row) -> CreativeRevision:
    return CreativeRevision(row["id"], row["creative_id"], row["parent_id"], row["source"],
                            json.loads(row["values_json"]), row["product_image_uri"], row["note"], row["created_at"])


def _review(row) -> Review:
    return Review(row["id"], row["creative_id"], row["creative_revision_id"], row["ai_call_id"], row["status"],
                  json.loads(row["result_json"]), row["created_at"])


class CreativeRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- reads
    def get(self, creative_id: str) -> Creative:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM creatives WHERE id = ?", (creative_id,)).fetchone()
        if row is None:
            raise CreativeNotFound(f"Draft '{creative_id}' not found")
        return _creative(row)

    def revision(self, revision_id: str) -> CreativeRevision:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM creative_revisions WHERE id = ?", (revision_id,)).fetchone()
        if row is None:
            raise CreativeNotFound(f"Revision '{revision_id}' not found")
        return _revision(row)

    def head(self, creative_id: str) -> CreativeRevision:
        return self.revision(self.get(creative_id).head_revision_id)

    def revisions(self, creative_id: str) -> list[CreativeRevision]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute("SELECT * FROM creative_revisions WHERE creative_id = ? ORDER BY created_at, rowid",
                                (creative_id,)).fetchall()
        return [_revision(r) for r in rows]

    def list(self, status: str = "open", limit: int = 10) -> list[Creative]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute("SELECT * FROM creatives WHERE status = ? ORDER BY updated_at DESC, rowid DESC LIMIT ?",
                                (status, limit)).fetchall()
        return [_creative(r) for r in rows]

    def can_undo(self, creative_id: str) -> bool:
        return self.head(creative_id).parent_id is not None

    def can_redo(self, creative_id: str) -> bool:
        with closing(self._db.connect()) as conn:
            return self._newest_child(conn, self.get(creative_id).head_revision_id) is not None

    # ---- writes
    def create(self, brand_id: str, template_id: str, values: dict[str, str], product_image_uri: str | None = None,
               *, copied_from_id: str | None = None, source: str = "create") -> Creative:
        cid, rid, now = _id(), _id(), _now()
        with closing(self._db.connect()) as conn, conn:
            conn.execute("INSERT INTO creatives VALUES (?,?,?,?,?,?,?,?,?)",
                         (cid, brand_id, template_id, "open", rid, copied_from_id, None, now, now))
            conn.execute("INSERT INTO creative_revisions VALUES (?,?,?,?,?,?,?,?)",
                         (rid, cid, None, source, json.dumps(values), product_image_uri, "", now))
        return self.get(cid)

    def add_revision(self, creative_id: str, source: str, values: dict[str, str],
                     product_image_uri: str | None = ..., note: str = "") -> CreativeRevision:
        """Add a child of the head. `product_image_uri=...` keeps the head's image. No change adds nothing."""
        creative = self.require_open(creative_id)
        head = self.revision(creative.head_revision_id)
        image = head.product_image_uri if product_image_uri is ... else product_image_uri
        if values == head.values and image == head.product_image_uri and source != "apply":
            return head
        rid, now = _id(), _now()
        with closing(self._db.connect()) as conn, conn:
            conn.execute("INSERT INTO creative_revisions VALUES (?,?,?,?,?,?,?,?)",
                         (rid, creative_id, head.id, source, json.dumps(values), image, note, now))
            conn.execute("UPDATE creatives SET head_revision_id = ?, updated_at = ? WHERE id = ?", (rid, now, creative_id))
        return self.revision(rid)

    def undo(self, creative_id: str) -> CreativeRevision:
        head = self.revision(self.require_open(creative_id).head_revision_id)
        if head.parent_id is None:
            raise NothingToUndo("Nothing to undo")
        self._move_head(creative_id, head.parent_id)
        return self.revision(head.parent_id)

    def redo(self, creative_id: str) -> CreativeRevision:
        creative = self.require_open(creative_id)
        with closing(self._db.connect()) as conn:
            child = self._newest_child(conn, creative.head_revision_id)
        if child is None:
            raise NothingToRedo("Nothing to redo")
        self._move_head(creative_id, child)
        return self.revision(child)

    def archive(self, creative_id: str) -> None:
        self.require_open(creative_id)
        self._set_status(creative_id, "archived")

    def unarchive(self, creative_id: str) -> None:
        if self.get(creative_id).status != "archived":
            raise CreativeClosed("Only an archived draft can be reopened")
        self._set_status(creative_id, "open")

    def mark_generated(self, creative_id: str, run_id: str) -> None:
        self.require_open(creative_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE creatives SET status = 'generated', run_id = ?, updated_at = ? WHERE id = ?",
                         (run_id, _now(), creative_id))

    def copy(self, creative_id: str) -> Creative:
        """Edit a copy: a new open draft with the source's head values (a generated creative stays unchanged)."""
        original = self.get(creative_id)
        head = self.revision(original.head_revision_id)
        return self.create(original.brand_id, original.template_id, head.values, head.product_image_uri,
                           copied_from_id=creative_id, source="copy")

    # ---- reviews and recorded outcomes
    def add_review(self, creative_id: str, revision_id: str, ai_call_id: int | None, status: str, result: dict) -> Review:
        rid = _id()
        with closing(self._db.connect()) as conn, conn:
            conn.execute("INSERT INTO creative_reviews VALUES (?,?,?,?,?,?,?)",
                         (rid, creative_id, revision_id, ai_call_id, status, json.dumps(result), _now()))
        return self.get_review(rid)

    def get_review(self, review_id: str) -> Review:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM creative_reviews WHERE id = ?", (review_id,)).fetchone()
        if row is None:
            raise CreativeNotFound(f"Review '{review_id}' not found")
        return _review(row)

    def latest_review(self, creative_id: str) -> Review | None:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM creative_reviews WHERE creative_id = ? AND status = 'ok'"
                               " ORDER BY created_at DESC, rowid DESC LIMIT 1", (creative_id,)).fetchone()
        return None if row is None else _review(row)

    def record_suggestions(self, creative_id: str, run_id: str, rows: list[dict]) -> None:
        now = _now()
        with closing(self._db.connect()) as conn, conn:
            conn.executemany(
                "INSERT INTO critique_suggestions (creative_id, run_id, ai_call_id, field, before, suggested, outcome,"
                " created_at) VALUES (?,?,?,?,?,?,?,?)",
                [(creative_id, run_id, r["ai_call_id"], r["field"], r["before"], r["suggested"], r["outcome"], now)
                 for r in rows])

    # ---- helpers
    def require_open(self, creative_id: str) -> Creative:
        creative = self.get(creative_id)
        if creative.status != "open":
            raise CreativeClosed("This creative can no longer be edited. Use Edit a copy.")
        return creative

    def _set_status(self, creative_id: str, status: str) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE creatives SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), creative_id))

    def _move_head(self, creative_id: str, revision_id: str) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE creatives SET head_revision_id = ?, updated_at = ? WHERE id = ?",
                         (revision_id, _now(), creative_id))

    @staticmethod
    def _newest_child(conn, revision_id: str) -> str | None:
        row = conn.execute("SELECT id FROM creative_revisions WHERE parent_id = ? ORDER BY created_at DESC, rowid DESC"
                           " LIMIT 1", (revision_id,)).fetchone()
        return None if row is None else row["id"]
