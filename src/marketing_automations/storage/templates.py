from __future__ import annotations

"""Template + revision repository (ADR 0002 #8). Nothing is ever deleted; undo moves the head back."""

import json
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .database import Database

SOURCES = ("ai_create", "ai_edit", "ai_suggest", "controls", "drag", "import", "seed", "copy", "promote")
KEEP_REVISIONS = 100  # newest revisions kept per template, plus protected ones (ADR 0004 #7)


class TemplateNotFound(Exception):
    pass


class CopyError(Exception):
    """A brand copy rule was broken (ADR 0008 #1); the API answers 409."""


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
    brand_id: str | None = None  # set on a brand copy; None means a base template (ADR 0008)
    base_template_id: str | None = None
    base_revision_id: str | None = None  # the base's published revision the copy was made from
    base_seen_revision_id: str | None = None  # the base's published revision the owner last saw
    ai_choices: dict = field(default_factory=dict)  # {feature: {model, effort}} (ADR 0012 #5)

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
    values = {k: row[k] for k in Template.__dataclass_fields__}
    return Template(**{**values, "ai_choices": json.loads(values["ai_choices"] or "{}")})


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
        reference_id: str | None = None, brand_id: str | None = None, base_template_id: str | None = None,
        base_revision_id: str | None = None, base_seen_revision_id: str | None = None, ai_choices: dict | None = None,
    ) -> tuple[Template, Revision]:
        tid, rid, now = template_id or new_id(), new_id(), _now()
        self._check_source(source)
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO templates (id, name, style, status, head_revision_id, published_revision_id,"
                " reference_image_uri, reference_thumb_uri, created_at, updated_at, reference_id, brand_id,"
                " base_template_id, base_revision_id, base_seen_revision_id, ai_choices)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, name, style, status, rid, None, reference_image_uri, reference_thumb_uri, now, now, reference_id,
                 brand_id, base_template_id, base_revision_id, base_seen_revision_id,
                 json.dumps(ai_choices) if ai_choices else None),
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
        if src.brand_id:
            raise CopyError("A brand copy cannot be duplicated. Promote it to a template instead.")
        return self.create(
            name=name or f"{src.name} (copy)", style=src.style, source="import", html=head.html, css=head.css,
            settings=head.settings, manifest=head.manifest, note=f"Duplicated from {src.name}",
            reference_image_uri=src.reference_image_uri, reference_thumb_uri=src.reference_thumb_uri,
            reference_id=src.reference_id, ai_choices=src.ai_choices,
        )

    # ---- brand copies (ADR 0008)
    def copy_target(self, base_id: str, brand_id: str):
        """Check the rules for a copy of this base for this brand. Returns (base, published revision, brand row)."""
        base = self.get(base_id)
        if base.brand_id:
            raise CopyError("A brand copy cannot be copied again. Copy the base template instead.")
        if base.status == "retired":
            raise CopyError("This template is retired. Restore it before making a copy.")
        pub = self.published(base_id)
        if pub is None:
            raise CopyError("Save this template before making a copy of it.")
        with closing(self._db.connect()) as conn:
            brand = conn.execute("SELECT name, status FROM brands WHERE id = ?", (brand_id,)).fetchone()
        if brand is None or brand["status"] != "active":
            raise CopyError("Pick an active brand for the copy.")
        return base, pub, brand

    def make_copy(self, base_id: str, brand_id: str, name: str) -> Template:
        """A draft copy of the base's published revision for one brand. Appears on Generate after its first Save."""
        if not name.strip():
            raise CopyError("Give the copy a name.")
        base, pub, brand = self.copy_target(base_id, brand_id)
        tpl, _ = self.create(
            name=name.strip(), style=base.style, source="copy", html=pub.html, css=pub.css, settings=pub.settings,
            manifest=pub.manifest, note=f"Copy of {base.name} for {brand['name']}",
            reference_image_uri=base.reference_image_uri, reference_thumb_uri=base.reference_thumb_uri,
            reference_id=base.reference_id, brand_id=brand_id, base_template_id=base_id,
            base_revision_id=pub.id, base_seen_revision_id=pub.id, ai_choices=base.ai_choices,
        )
        return tpl

    def promote(self, copy_id: str, name: str) -> Template:
        """A new, unlinked draft base template from the copy's published revision. The copy is untouched."""
        src = self.get(copy_id)
        if not src.brand_id:
            raise CopyError("Only a brand copy can be promoted.")
        if not name.strip():
            raise CopyError("Give the new template a name.")
        pub = self.published(copy_id)
        if pub is None:
            raise CopyError("Save this copy before promoting it.")
        with closing(self._db.connect()) as conn:
            brand = conn.execute("SELECT name FROM brands WHERE id = ?", (src.brand_id,)).fetchone()
        tpl, _ = self.create(
            name=name.strip(), style=src.style, source="promote", html=pub.html, css=pub.css, settings=pub.settings,
            manifest=pub.manifest, note=f"Promoted from {src.name} ({brand['name'] if brand else src.brand_id})",
            reference_image_uri=src.reference_image_uri, reference_thumb_uri=src.reference_thumb_uri,
            reference_id=src.reference_id, ai_choices=src.ai_choices,
        )
        return tpl

    def dismiss_base_note(self, copy_id: str) -> Template:
        """Mark the base's current published revision as seen. Not a revision; updated_at is left alone."""
        tpl = self.get(copy_id)
        if not tpl.base_template_id:
            raise CopyError("Only a brand copy has a base-template note.")
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "UPDATE templates SET base_seen_revision_id = (SELECT published_revision_id FROM templates"
                " WHERE id = ?) WHERE id = ?", (tpl.base_template_id, copy_id))
        return self.get(copy_id)

    def notes(self) -> dict[str, dict]:
        """Derived fields for every template, one query: kind, brand and base names, and the two notes."""
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT t.id, t.brand_id, t.base_template_id, t.base_seen_revision_id, br.name AS brand_name,"
                " b.name AS base_name, b.status AS base_status, b.published_revision_id AS base_published"
                " FROM templates t LEFT JOIN templates b ON b.id = t.base_template_id"
                " LEFT JOIN brands br ON br.id = t.brand_id").fetchall()
        return {r["id"]: {
            "kind": "copy" if r["brand_id"] else "base", "brand_name": r["brand_name"], "base_name": r["base_name"],
            "base_changed": bool(r["base_template_id"]) and r["base_published"] != r["base_seen_revision_id"],
            "base_retired": r["base_status"] == "retired",
        } for r in rows}

    def list_for_generate(self, brand_id: str | None) -> list[Template]:
        """Active, published templates for Generate: the brand's copies first (newest first), then base templates."""
        with closing(self._db.connect()) as conn:
            brand = conn.execute("SELECT status FROM brands WHERE id = ?", (brand_id,)).fetchone() if brand_id else None
        show_copies = brand is not None and brand["status"] == "active"
        active = [t for t in self.list(status="active") if t.published_revision_id]
        copies = [t for t in active if show_copies and t.brand_id == brand_id]
        return copies + [t for t in active if not t.brand_id]

    def set_choice(self, template_id: str, feature: str, choice: dict) -> None:
        """Remember an action's model and effort. Not a change to the design; updated_at is left alone."""
        choices = {**self.get(template_id).ai_choices, feature: choice}
        with closing(self._db.connect()) as conn, conn:
            conn.execute("UPDATE templates SET ai_choices = ? WHERE id = ?", (json.dumps(choices), template_id))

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
