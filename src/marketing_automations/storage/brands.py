from __future__ import annotations

"""Brand + revision repository (ADR 0003 #1, #2). Revisions are immutable; nothing is ever deleted."""

import json
import re
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from .database import Database
from .templates import new_id

SOURCES = ("create", "edit", "restore", "import", "seed")
BRAND_ID = re.compile(r"^[a-z0-9_-]+$")
# Words used as API path segments under /api/brands/, so a brand can never be named like a route.
RESERVED_IDS = {"all", "meta", "import", "preview", "resolve-colors", "new"}


class BrandNotFound(Exception):
    pass


@dataclass(frozen=True)
class BrandRevision:
    id: str
    brand_id: str
    parent_id: str | None
    source: str
    colors: dict  # BrandColors as a dict (5 core roles + overrides)
    fonts: dict  # {"heading": font_id | None, "body": font_id | None}
    logo_uri: str
    reference_image_uri: str | None
    reference_thumb_uri: str | None
    extraction: dict | None
    note: str
    created_at: str


@dataclass(frozen=True)
class Brand:
    id: str
    name: str
    status: str  # draft | active | retired
    current_revision_id: str | None
    created_at: str
    updated_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(name: str) -> str:
    """'Café Nero & Co' -> 'cafe-nero-co'. Falls back to 'brand' when nothing usable is left."""
    ascii_ = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")[:40].strip("-")
    return slug or "brand"


def _rev(row) -> BrandRevision:
    return BrandRevision(
        id=row["id"], brand_id=row["brand_id"], parent_id=row["parent_id"], source=row["source"],
        colors=json.loads(row["colors"]), fonts=json.loads(row["fonts"]), logo_uri=row["logo_uri"],
        reference_image_uri=row["reference_image_uri"], reference_thumb_uri=row["reference_thumb_uri"],
        extraction=json.loads(row["extraction"]) if row["extraction"] else None, note=row["note"],
        created_at=row["created_at"],
    )


def _brand(row) -> Brand:
    return Brand(**{k: row[k] for k in Brand.__dataclass_fields__})


class BrandRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- reads
    def get(self, brand_id: str) -> Brand:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
        if row is None:
            raise BrandNotFound(brand_id)
        return _brand(row)

    def exists(self, brand_id: str) -> bool:
        with closing(self._db.connect()) as conn:
            return conn.execute("SELECT 1 FROM brands WHERE id = ?", (brand_id,)).fetchone() is not None

    def list(self, status: str | None = None) -> list[Brand]:
        q, args = "SELECT * FROM brands", ()
        if status:
            q, args = q + " WHERE status = ?", (status,)
        with closing(self._db.connect()) as conn:
            return [_brand(r) for r in conn.execute(q + " ORDER BY name COLLATE NOCASE, id", args).fetchall()]

    def get_revision(self, revision_id: str) -> BrandRevision:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM brand_revisions WHERE id = ?", (revision_id,)).fetchone()
        if row is None:
            raise BrandNotFound(revision_id)
        return _rev(row)

    def current(self, brand_id: str) -> BrandRevision | None:
        rid = self.get(brand_id).current_revision_id
        return self.get_revision(rid) if rid else None

    def history(self, brand_id: str) -> list[BrandRevision]:
        """All revisions, newest first."""
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM brand_revisions WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)
            ).fetchall()
        return [_rev(r) for r in rows]

    # ---- writes
    def unique_id(self, name: str) -> str:
        base = slugify(name)
        candidate, n = base, 1
        while candidate in RESERVED_IDS or self.exists(candidate):
            n += 1
            candidate = f"{base}-{n}"
        return candidate

    def create_draft(self, name: str, brand_id: str | None = None) -> Brand:
        """A brand with no revision yet: hidden from generation, but AI costs can attach to it."""
        bid, now = brand_id or self.unique_id(name), _now()
        if not BRAND_ID.match(bid):
            raise ValueError(f"Invalid brand id {bid!r}")
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO brands (id, name, status, current_revision_id, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?)", (bid, name, "draft", None, now, now),
            )
        return self.get(bid)

    def add_revision(
        self, brand_id: str, *, source: str, colors: dict, fonts: dict, logo_uri: str,
        reference_image_uri: str | None = None, reference_thumb_uri: str | None = None,
        extraction: dict | None = None, note: str = "", name: str | None = None,
    ) -> BrandRevision:
        """Save = a new immutable revision that becomes current immediately. A draft becomes active."""
        if source not in SOURCES:
            raise ValueError(f"Unknown revision source {source!r}")
        brand = self.get(brand_id)
        rid, now = new_id(), _now()
        status = "active" if brand.status == "draft" else brand.status
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO brand_revisions (id, brand_id, parent_id, source, colors, fonts, logo_uri,"
                " reference_image_uri, reference_thumb_uri, extraction, note, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (rid, brand_id, brand.current_revision_id, source, json.dumps(colors), json.dumps(fonts), logo_uri,
                 reference_image_uri, reference_thumb_uri, json.dumps(extraction) if extraction is not None else None,
                 note, now),
            )
            conn.execute(
                "UPDATE brands SET current_revision_id = ?, status = ?, name = ?, updated_at = ? WHERE id = ?",
                (rid, status, name or brand.name, now, brand_id),
            )
        return self.get_revision(rid)

    def restore(self, brand_id: str, revision_id: str) -> BrandRevision:
        """Copy an old revision as a new one; history is never rewritten."""
        old = self.get_revision(revision_id)
        if old.brand_id != brand_id:
            raise BrandNotFound(revision_id)
        return self.add_revision(
            brand_id, source="restore", colors=old.colors, fonts=old.fonts, logo_uri=old.logo_uri,
            reference_image_uri=old.reference_image_uri, reference_thumb_uri=old.reference_thumb_uri,
            extraction=old.extraction, note=f"Restored the version from {old.created_at[:16].replace('T', ' ')}",
        )

    def rename(self, brand_id: str, name: str) -> Brand:
        self.get(brand_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE brands SET name = ?, updated_at = ? WHERE id = ?", (name, _now(), brand_id))
        return self.get(brand_id)

    def retire(self, brand_id: str) -> Brand:
        return self._set_status(brand_id, "retired")

    def unretire(self, brand_id: str) -> Brand:
        brand = self.get(brand_id)
        return self._set_status(brand_id, "active" if brand.current_revision_id else "draft")

    def _set_status(self, brand_id: str, status: str) -> Brand:
        self.get(brand_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE brands SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), brand_id))
        return self.get(brand_id)
