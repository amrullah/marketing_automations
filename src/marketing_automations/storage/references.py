from __future__ import annotations

"""Reference library repository (ADR 0007): scouted reference ads, their tags, and the templates made from them.

Nothing is ever deleted; a reference is retired instead.
"""

import hashlib
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .database import Database
from .templates import new_id

MAX_TAGS = 10
MAX_TAG_CHARS = 30
MAX_NAME_CHARS = 80
DEFAULT_NAME = "Untitled reference"


class ReferenceNotFound(Exception):
    pass


class ReferenceRetired(Exception):
    pass


class ReferenceInvalid(Exception):
    """A name, link or tag list the library will not accept."""


@dataclass(frozen=True)
class ReferenceAd:
    id: str
    name: str
    source_url: str | None
    note: str | None
    status: str  # active | retired
    content_hash: str
    image_uri: str
    ai_uri: str
    thumb_uri: str
    created_at: str
    updated_at: str
    tags: list[str] = field(default_factory=list)
    template_count: int = 0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalise_tag(text: str) -> str:
    """Lowercase, trim and collapse whitespace, so 'SaaS' and ' saas ' are one tag."""
    return re.sub(r"\s+", " ", text.strip().lower())


def normalise_tags(tags: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for t in tags:
        n = normalise_tag(t)
        if n:
            seen[n] = None
    out = sorted(seen)
    if len(out) > MAX_TAGS:
        raise ReferenceInvalid(f"A reference can have at most {MAX_TAGS} tags")
    for t in out:
        if len(t) > MAX_TAG_CHARS:
            raise ReferenceInvalid(f"A tag can be at most {MAX_TAG_CHARS} characters")
    return out


def default_name(filename: str | None) -> str:
    """File name without extension, '_' and '-' as spaces, trimmed, capped; a fallback when nothing is left."""
    stem = (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    name = re.sub(r"\s+", " ", re.sub(r"[_-]+", " ", stem)).strip()[:MAX_NAME_CHARS].strip()
    return name or DEFAULT_NAME


def check_source_url(url: str | None) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    if not re.match(r"^https?://[^\s/]+", url, re.IGNORECASE):
        raise ReferenceInvalid("The source link must start with http:// or https://")
    return url


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    if not name:
        raise ReferenceInvalid("A reference needs a name")
    if len(name) > 200:
        raise ReferenceInvalid("The name is too long")
    return name


_COUNT = ("(SELECT COUNT(*) FROM templates t WHERE t.reference_id = r.id"
          " AND t.published_revision_id IS NOT NULL)")


class ReferenceRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- reads
    def get(self, reference_id: str) -> ReferenceAd:
        with closing(self._db.connect()) as conn:
            row = conn.execute(f"SELECT r.*, {_COUNT} AS template_count FROM reference_ads r WHERE r.id = ?",
                               (reference_id,)).fetchone()
            if row is None:
                raise ReferenceNotFound(reference_id)
            return self._ad(conn, row)

    def by_hash(self, digest: str) -> ReferenceAd | None:
        with closing(self._db.connect()) as conn:
            row = conn.execute(f"SELECT r.*, {_COUNT} AS template_count FROM reference_ads r"
                               " WHERE r.content_hash = ?", (digest,)).fetchone()
            return self._ad(conn, row) if row else None

    def list(self, *, tag: str | None = None, include_retired: bool = False) -> list[ReferenceAd]:
        q, args = f"SELECT r.*, {_COUNT} AS template_count FROM reference_ads r WHERE 1=1", []
        if not include_retired:
            q += " AND r.status = 'active'"
        if tag:
            q += (" AND EXISTS (SELECT 1 FROM reference_ad_tags b JOIN reference_tags g ON g.id = b.tag_id"
                  " WHERE b.reference_id = r.id AND g.text = ?)")
            args.append(normalise_tag(tag))
        with closing(self._db.connect()) as conn:
            rows = conn.execute(q + " ORDER BY r.created_at DESC, r.rowid DESC", args).fetchall()
            return [self._ad(conn, r) for r in rows]

    def tag_counts(self) -> list[dict]:
        """Tags used by at least one reference, most used first."""
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT g.text AS text, COUNT(*) AS count FROM reference_tags g"
                " JOIN reference_ad_tags b ON b.tag_id = g.id GROUP BY g.id ORDER BY count DESC, g.text").fetchall()
        return [{"text": r["text"], "count": r["count"]} for r in rows]

    def templates_made_from(self, reference_id: str) -> list[dict]:
        """Templates saved at least once, newest first; retired ones included (the caller marks them)."""
        self.get(reference_id)
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT id, name, status, brand_id FROM templates WHERE reference_id = ? AND published_revision_id IS NOT NULL"
                " ORDER BY updated_at DESC, rowid DESC", (reference_id,)).fetchall()
        return [{"id": r["id"], "name": r["name"], "status": r["status"], "brand_id": r["brand_id"]} for r in rows]

    # ---- writes
    def create(self, *, reference_id: str, name: str, digest: str, image_uri: str, ai_uri: str,
               thumb_uri: str) -> ReferenceAd:
        now = _now()
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO reference_ads (id, name, status, content_hash, image_uri, ai_uri, thumb_uri,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (reference_id, clean_name(name), "active", digest, image_uri, ai_uri, thumb_uri, now, now))
        return self.get(reference_id)

    def remove(self, reference_id: str) -> None:
        """Only for rolling back an upload whose files could not be written; never for a finished reference."""
        with closing(self._db.connect()) as conn, conn:
            conn.execute("DELETE FROM reference_ads WHERE id = ?", (reference_id,))

    def update(self, reference_id: str, changes: dict) -> ReferenceAd:
        """Edit name, source_url, note, tags. Only keys present in `changes` are touched."""
        self.get(reference_id)
        sets, args = [], []
        if "name" in changes:
            sets.append("name = ?"), args.append(clean_name(changes["name"]))
        if "source_url" in changes:
            sets.append("source_url = ?"), args.append(check_source_url(changes["source_url"]))
        if "note" in changes:
            note = (changes["note"] or "").strip()
            sets.append("note = ?"), args.append(note or None)
        tags = normalise_tags(changes["tags"]) if "tags" in changes else None
        with closing(self._db.connect()) as conn, conn:
            if sets:
                conn.execute(f"UPDATE reference_ads SET {', '.join(sets)}, updated_at = ? WHERE id = ?",
                             (*args, _now(), reference_id))
            if tags is not None:
                conn.execute("DELETE FROM reference_ad_tags WHERE reference_id = ?", (reference_id,))
                for t in tags:
                    conn.execute("INSERT OR IGNORE INTO reference_tags (text) VALUES (?)", (t,))
                    tag_id = conn.execute("SELECT id FROM reference_tags WHERE text = ?", (t,)).fetchone()["id"]
                    conn.execute("INSERT INTO reference_ad_tags (reference_id, tag_id) VALUES (?,?)",
                                 (reference_id, tag_id))
                conn.execute("UPDATE reference_ads SET updated_at = ? WHERE id = ?", (_now(), reference_id))
        return self.get(reference_id)

    def set_status(self, reference_id: str, status: str) -> ReferenceAd:
        self.get(reference_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE reference_ads SET status = ?, updated_at = ? WHERE id = ?",
                         (status, _now(), reference_id))
        return self.get(reference_id)

    # ---- internals
    @staticmethod
    def _ad(conn: sqlite3.Connection, row: sqlite3.Row) -> ReferenceAd:
        tags = [r["text"] for r in conn.execute(
            "SELECT g.text FROM reference_ad_tags b JOIN reference_tags g ON g.id = b.tag_id"
            " WHERE b.reference_id = ? ORDER BY g.text", (row["id"],))]
        fields = {k: row[k] for k in ReferenceAd.__dataclass_fields__ if k not in ("tags", "template_count")}
        return ReferenceAd(**fields, tags=tags, template_count=row["template_count"])


__all__ = ["ReferenceRepository", "ReferenceAd", "ReferenceNotFound", "ReferenceRetired", "ReferenceInvalid",
           "content_hash", "default_name", "normalise_tags", "new_id"]
