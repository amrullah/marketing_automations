from __future__ import annotations

"""Template + revision repository (ADR 0002 #8). Nothing is ever deleted; undo moves the head back."""

import json
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from .database import Database

SOURCES = ("ai_create", "ai_edit", "ai_suggest", "controls", "drag", "import", "seed")
KEEP_REVISIONS = 100  # newest revisions kept per template, plus protected ones (ADR 0004 #7)


class TemplateNotFound(Exception):
    pass


class NothingToUndo(Exception):
    pass


class NothingToRedo(Exception):
    pass


@dataclass(frozen=True)
class Revision:
    id: str
    template_id: str
    parent_id: str | None
    source: str
    html: str
    css: str
    settings: dict
    manifest: dict
    note: str
    created_at: str


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    style: str
    status: str  # draft | active | retired
    head_revision_id: str | None
    published_revision_id: str | None
    reference_image_uri: str | None
    reference_thumb_uri: str | None
    created_at: str
    updated_at: str
    reference_id: str | None = None  # library reference this template was started from (ADR 0007)

    @property
    def has_unpublished_changes(self) -> bool:
        return self.head_revision_id != self.published_revision_id


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _rev(row) -> Revision:
    return Revision(
        id=row["id"], template_id=row["template_id"], parent_id=row["parent_id"], source=row["source"],
        html=row["html"], css=row["css"], settings=json.loads(row["settings"]),
        manifest=json.loads(row["manifest"]), note=row["note"], created_at=row["created_at"],
    )


def _tpl(row) -> Template:
    return Template(**{k: row[k] for k in Template.__dataclass_fields__})


class TemplateRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- reads
    def get(self, template_id: str) -> Template:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if row is None:
            raise TemplateNotFound(template_id)
        return _tpl(row)

    def exists(self, template_id: str) -> bool:
        with closing(self._db.connect()) as conn:
            return conn.execute("SELECT 1 FROM templates WHERE id = ?", (template_id,)).fetchone() is not None

    def list(self, status: str | None = None) -> list[Template]:
        q, args = "SELECT * FROM templates", ()
        if status:
            q, args = q + " WHERE status = ?", (status,)
        with closing(self._db.connect()) as conn:
            return [_tpl(r) for r in conn.execute(q + " ORDER BY updated_at DESC, id", args).fetchall()]

    def get_revision(self, revision_id: str) -> Revision:
        with closing(self._db.connect()) as conn:
            row = conn.execute("SELECT * FROM template_revisions WHERE id = ?", (revision_id,)).fetchone()
        if row is None:
            raise TemplateNotFound(revision_id)
        return _rev(row)

    def head(self, template_id: str) -> Revision:
        return self.get_revision(self.get(template_id).head_revision_id)

    def published(self, template_id: str) -> Revision | None:
        pid = self.get(template_id).published_revision_id
        return self.get_revision(pid) if pid else None

    def history(self, template_id: str) -> list[Revision]:
        """All revisions, newest first (includes branches abandoned by undo)."""
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM template_revisions WHERE template_id = ? ORDER BY created_at DESC, rowid DESC",
                (template_id,),
            ).fetchall()
        return [_rev(r) for r in rows]

    # ---- writes
    def create(
        self, *, name: str, style: str, source: str, html: str, css: str, settings: dict, manifest: dict,
        note: str = "", template_id: str | None = None, status: str = "draft",
        reference_image_uri: str | None = None, reference_thumb_uri: str | None = None,
        reference_id: str | None = None,
    ) -> tuple[Template, Revision]:
        tid, rid, now = template_id or new_id(), new_id(), _now()
        self._check_source(source)
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO templates (id, name, style, status, head_revision_id, published_revision_id,"
                " reference_image_uri, reference_thumb_uri, created_at, updated_at, reference_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (tid, name, style, status, rid, None, reference_image_uri, reference_thumb_uri, now, now, reference_id),
            )
            self._insert_revision(conn, rid, tid, None, source, html, css, settings, manifest, note, now)
        return self.get(tid), self.get_revision(rid)

    def add_revision(
        self, template_id: str, *, source: str, html: str, css: str, settings: dict, manifest: dict, note: str = ""
    ) -> Revision:
        """New child of the current head; becomes the head. Nothing is lost."""
        self._check_source(source)
        tpl = self.get(template_id)
        rid, now = new_id(), _now()
        with closing(self._db.connect()) as conn, conn:
            self._insert_revision(conn, rid, template_id, tpl.head_revision_id, source, html, css, settings,
                                  manifest, note, now)
            conn.execute("UPDATE templates SET head_revision_id = ?, updated_at = ? WHERE id = ?",
                         (rid, now, template_id))
            self._prune(conn, template_id)
        return self.get_revision(rid)

    def can_redo(self, template_id: str) -> bool:
        with closing(self._db.connect()) as conn:
            return self._newest_child(conn, self.get(template_id).head_revision_id) is not None

    def redo(self, template_id: str) -> Revision:
        with closing(self._db.connect()) as conn:
            child = self._newest_child(conn, self.get(template_id).head_revision_id)
        if child is None:
            raise NothingToRedo("Nothing to redo")
        return self.go_to(template_id, child)

    def undo(self, template_id: str) -> Revision:
        head = self.head(template_id)
        if head.parent_id is None:
            raise NothingToUndo("Already at the first version")
        return self.go_to(template_id, head.parent_id)

    def go_to(self, template_id: str, revision_id: str) -> Revision:
        rev = self.get_revision(revision_id)
        if rev.template_id != template_id:
            raise TemplateNotFound(revision_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET head_revision_id = ?, updated_at = ? WHERE id = ?",
                         (revision_id, _now(), template_id))
        return rev

    def publish(self, template_id: str, name: str | None = None) -> Template:
        """Caller must have run the stress test on the head (passed, or overridden by the user). Sets published = head, status active."""
        tpl = self.get(template_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "UPDATE templates SET published_revision_id = head_revision_id, status = 'active',"
                " name = ?, updated_at = ? WHERE id = ?",
                (name or tpl.name, _now(), template_id),
            )
        return self.get(template_id)

    def rename(self, template_id: str, name: str) -> Template:
        self.get(template_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET name = ?, updated_at = ? WHERE id = ?", (name, _now(), template_id))
        return self.get(template_id)

    def retire(self, template_id: str) -> Template:
        self.get(template_id)
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET status = 'retired', updated_at = ? WHERE id = ?", (_now(), template_id))
        return self.get(template_id)

    def unretire(self, template_id: str) -> Template:
        tpl = self.get(template_id)
        status = "active" if tpl.published_revision_id else "draft"
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), template_id))
        return self.get(template_id)

    def duplicate(self, template_id: str, name: str | None = None) -> tuple[Template, Revision]:
        src, head = self.get(template_id), self.head(template_id)
        return self.create(
            name=name or f"{src.name} (copy)", style=src.style, source="import", html=head.html, css=head.css,
            settings=head.settings, manifest=head.manifest, note=f"Duplicated from {src.name}",
            reference_image_uri=src.reference_image_uri, reference_thumb_uri=src.reference_thumb_uri,
            reference_id=src.reference_id,
        )

    def set_reference(self, template_id: str, image_uri: str, thumb_uri: str) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET reference_image_uri = ?, reference_thumb_uri = ? WHERE id = ?",
                         (image_uri, thumb_uri, template_id))

    # ---- internals
    @staticmethod
    def _newest_child(conn, revision_id: str) -> str | None:
        row = conn.execute("SELECT id FROM template_revisions WHERE parent_id = ? ORDER BY created_at DESC, rowid DESC"
                           " LIMIT 1", (revision_id,)).fetchone()
        return None if row is None else row["id"]

    @staticmethod
    def _prune(conn, template_id: str) -> None:
        """Keep the newest KEEP_REVISIONS plus head, published and run revisions; re-point orphaned children."""
        rows = conn.execute("SELECT id, parent_id FROM template_revisions WHERE template_id = ?"
                            " ORDER BY created_at DESC, rowid DESC", (template_id,)).fetchall()
        if len(rows) <= KEEP_REVISIONS:
            return
        tpl = conn.execute("SELECT head_revision_id, published_revision_id FROM templates WHERE id = ?",
                           (template_id,)).fetchone()
        keep = {r["id"] for r in rows[:KEEP_REVISIONS]} | {tpl["head_revision_id"], tpl["published_revision_id"]}
        keep |= {r["revision_id"] for r in conn.execute(
            "SELECT DISTINCT revision_id FROM runs WHERE template_id = ?", (template_id,))}
        parent = {r["id"]: r["parent_id"] for r in rows}
        gone = [i for i in parent if i not in keep]
        for rid in keep & parent.keys():
            p = parent[rid]
            while p is not None and p not in keep:
                p = parent.get(p)
            if p != parent[rid]:
                conn.execute("UPDATE template_revisions SET parent_id = ? WHERE id = ?", (p, rid))
        marks = ",".join("?" * len(gone))
        conn.execute(f"UPDATE ai_calls SET revision_id = NULL WHERE revision_id IN ({marks})", gone)
        conn.execute(f"DELETE FROM template_revisions WHERE id IN ({marks})", gone)

    @staticmethod
    def _check_source(source: str) -> None:
        if source not in SOURCES:
            raise ValueError(f"Unknown revision source {source!r}")

    @staticmethod
    def _insert_revision(conn, rid, tid, parent, source, html, css, settings, manifest, note, now) -> None:
        conn.execute(
            "INSERT INTO template_revisions (id, template_id, parent_id, source, html, css, settings, manifest,"
            " note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (rid, tid, parent, source, html, css, json.dumps(settings), json.dumps(manifest), note, now),
        )
