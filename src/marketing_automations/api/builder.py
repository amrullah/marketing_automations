"""Template Builder HTTP API. Thin: all logic lives in builder.service."""

import hashlib
import logging
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from ..ai.backend import AIError, AIRefused
from ..ai.images import MAX_UPLOAD_BYTES, InvalidImage, check_image
from ..brand.resolve import BrandError, BrandNotAvailable
from ..design import fonts, guided
from ..design.colors import PRESET_PALETTES
from ..design.fields import CATALOG, STYLES
from ..design.models import LOGO_CORNERS, POSITION_PRESETS
from ..ai.features import TEMPLATE_FEATURES
from ..builder.drafts import MAX_DRAFTS, DraftConflict, DraftService
from ..builder.service import BuilderError, BuilderService, RoundRejected, StressFailed
from ..costs.calls import CallLog
from ..costs.pricing import MissingPrice, cost_fields
from ..rendering.renderer import RenderError
from ..settings import Settings
from ..storage.brands import BrandRepository
from ..storage.references import MAX_TAG_CHARS, MAX_TAGS, ReferenceNotFound, ReferenceRepository
from ..builder.template_io import ImportError_, export_template, import_template_with_message
from ..storage.templates import CopyError, NothingToRedo, NothingToUndo, Revision, Template, TemplateNotFound, TemplateRepository


log = logging.getLogger(__name__)


class ChoiceIn(BaseModel):
    """A model and effort. Without a model, the remembered choice or the Settings default is used."""

    model: str | None = None
    effort: str | None = None


class ChatIn(ChoiceIn):
    message: str
    history: list[dict] = []


class DraftChoice(BaseModel):
    model: str
    effort: str | None = None


class AddedDraft(DraftChoice):
    round: int | None = None  # the latest round when left out


Tags = Annotated[list[Annotated[str, Field(max_length=MAX_TAG_CHARS)]], Field(max_length=MAX_TAGS)]


class GuidedIn(BaseModel):
    """What the owner chose in the form. An input that is null or left out means "Let the AI decide"."""

    inputs: dict[str, str | None] = {}
    prompt: str = ""  # the free text


class CheckIn(GuidedIn):
    style: str = "minimal_product"
    tags: Tags = []
    reference_id: str | None = None


class RoundIn(GuidedIn):
    tags_used: Tags = []
    tags_removed: Tags = []
    choices: list[DraftChoice] = Field(min_length=1, max_length=MAX_DRAFTS)


class BriefIn(RoundIn):
    style: str = "minimal_product"
    name: str | None = None
    reference_id: str | None = None
    choices: list[DraftChoice] = Field([], max_length=MAX_DRAFTS)


class ControlsIn(BaseModel):
    settings: dict | None = None
    max_chars: dict[str, int] | None = None
    product_image_mode: Literal["cutout", "photo"] | None = None
    source: Literal["controls", "drag"] = "controls"  # a completed drag, resize or nudge is source "drag"


class PreviewIn(BaseModel):
    palette: str | None = "light"
    brand: str | None = None
    mode: Literal["short", "long", "max"] = "long"
    values: dict[str, str] = {}
    product_uri: str | None = None
    settings: dict | None = None
    token: str = ""  # echoed in the rectangles the preview reports, so the page can tell which load they belong to


def _rev(r: Revision) -> dict:
    return {"id": r.id, "parent_id": r.parent_id, "source": r.source, "note": r.note, "created_at": r.created_at}


_NO_NOTES = {"kind": "base", "brand_name": None, "base_name": None, "base_changed": False, "base_retired": False}


def _tpl(t: Template, cost: int = 0, notes: dict | None = None) -> dict:
    d = {**asdict(t), **(notes or _NO_NOTES)}
    d["has_unpublished_changes"] = t.has_unpublished_changes
    return {**d, **cost_fields("cost", cost)}


def build_router(
    settings: Settings, templates: TemplateRepository, calls: CallLog, svc: BuilderService, brands: BrandRepository,
    references: ReferenceRepository, drafts: DraftService,
) -> APIRouter:
    r = APIRouter(prefix="/api/builder")

    def tp(t: Template, cost: int = 0, notes: dict | None = None) -> dict:
        return _tpl(t, cost, notes if notes is not None else templates.notes().get(t.id))

    def guarded(fn):
        """Run a service call and translate its errors into HTTP responses a non-technical user can read.

        Every translated error is logged. Server-side failures (5xx, AI service errors) log the full traceback
        including the original exception chain, because the HTTP response only carries a friendly message.
        """
        try:
            return fn()
        except TemplateNotFound as exc:
            status, detail, trace = 404, "Template not found", False
            err = exc
        except StressFailed as exc:
            status, detail, trace = 422, {"message": str(exc), "stress": _stress(exc.result, None)}, False
            err = exc
        except RoundRejected as exc:
            status, detail, trace = 422, {"message": str(exc), "violations": exc.violations}, False
            err = exc
        except MissingPrice as exc:
            status, detail, trace = 409, str(exc), False
            err = exc
        except AIRefused as exc:
            status, detail, trace = 422, str(exc), False
            err = exc
        except AIError as exc:
            status, detail, trace = 502, str(exc), True
            err = exc
        except (BuilderError, InvalidImage, ImportError_) as exc:
            status, detail, trace = 422, str(exc), False
            err = exc
        except (CopyError, NothingToUndo, NothingToRedo, DraftConflict) as exc:
            status, detail, trace = 409, str(exc), False
            err = exc
        except BrandNotAvailable as exc:
            status, detail, trace = 404, str(exc), False
            err = exc
        except (BrandError, RenderError) as exc:
            status, detail, trace = 500, str(exc), True
            err = exc
        log.log(logging.ERROR if trace else logging.WARNING, "Builder request failed -> HTTP %s: %s: %s",
                status, type(err).__name__, err, exc_info=err if trace else None)
        raise HTTPException(status, detail=detail) from err

    def _stress(result, folder) -> dict:
        return {
            "passed": result.passed, "fit_issues": result.fit_issues, "contrast_warnings": result.contrast_warnings,
            "contrast_unknown": result.contrast_unknown,
            "shots": [{"label": s.label, "url": settings.media_url(f"{folder}/{s.png.name}")} for s in result.shots]
            if folder else [],
        }

    def _outcome(o) -> dict:
        return {"template": tp(o.template, o.total_cost_micro_usd), "revision": _rev(o.revision),
                "notes": o.notes, **cost_fields("round_cost", o.round_cost_micro_usd),
                **cost_fields("total_cost", o.total_cost_micro_usd)}

    def _state(tid: str) -> dict:
        t, head = templates.get(tid), templates.head(tid)
        pub = templates.published(tid)
        return {
            "template": tp(t, calls.total_for_template(tid)),
            "head": {**_rev(head), "html": head.html, "css": head.css, "settings": head.settings,
                     "manifest": head.manifest},
            "published_revision_id": pub.id if pub else None,
            "history": [_rev(x) for x in templates.history(tid)],
            "can_redo": templates.can_redo(tid),
            "calls": calls.for_template(tid),
            "ai_choices": {f: {**choice, "note": note} for f in TEMPLATE_FEATURES
                           for choice, note in [svc.choice_for(t, f)]},
            "drafts": drafts.drafts(tid),
            "missing_note": svc.missing_note(tid),
            "reference_url": settings.media_url(t.reference_thumb_uri) if t.reference_thumb_uri else None,
        }

    @r.get("/meta")
    def meta() -> dict:
        return {
            "ai_configured": svc.ai_configured(),
            "styles": [{"id": k, "label": v["label"], "fields": v["fields"]} for k, v in STYLES.items()],
            "palettes": list(PRESET_PALETTES),
            "fonts": [asdict(f) for f in fonts.catalog().values()],
            "fields": [{"key": k, "label": f.label, "kind": f.kind, "max_chars": f.max_chars,
                        "default_max": f.default_max} for k, f in CATALOG.items()],
            "positions": list(POSITION_PRESETS), "logo_corners": list(LOGO_CORNERS),
            "brands": [{"id": b.id, "name": b.name} for b in brands.list(status="active")],
            "ai_options": svc.config.template_options(),
            "guided_inputs": guided.for_form(),
        }

    @r.get("/templates")
    def list_templates() -> list[dict]:
        notes = templates.notes()
        return [tp(t, calls.total_for_template(t.id), notes.get(t.id)) for t in templates.list()]

    @r.post("/templates", status_code=201)
    def duplicate(from_template_id: str = Form(...), name: str | None = Form(None)) -> dict:
        """Copy a template, with its model choices. New designs start at /templates/drafts."""
        return guarded(lambda: _outcome(svc.create(style="", name=name or None, from_template_id=from_template_id)))

    def known_reference(reference_id: str | None):
        if not reference_id:
            return None
        try:
            return references.get(reference_id)
        except ReferenceNotFound:
            raise HTTPException(404, detail="Reference not found") from None

    def library_reference(reference_id: str | None):
        """A reference comes only from the library (ADR 0007): upload to /api/references first."""
        ref = known_reference(reference_id)
        if ref is None:
            return None
        if ref.status == "retired":
            raise HTTPException(409, detail="That reference is retired. Restore it to start a template from it.")
        return ref

    # ---- first drafts (ADR 0012 #2). Declared before /templates/{tid}, or "drafts" is read as a template ID.
    @r.post("/templates/drafts", status_code=202)
    def start_drafts(body: BriefIn) -> dict:
        ref = library_reference(body.reference_id)
        return guarded(lambda: drafts.view(drafts.start(
            style=body.style, name=(body.name or "").strip() or None, prompt=body.prompt, reference=ref,
            choices=[c.model_dump() for c in body.choices], inputs=body.inputs, tags_used=body.tags_used,
            tags_removed=body.tags_removed)))

    @r.post("/templates/drafts/check")
    def check_brief(body: CheckIn) -> dict:
        """The request text and the wording to point out. A retired reference is fine: its brief may be older."""
        ref = known_reference(body.reference_id)
        return guarded(lambda: drafts.check(style=body.style, inputs=body.inputs, tags=body.tags, prompt=body.prompt,
                                            has_reference=ref is not None))

    @r.get("/templates/drafts")
    def list_drafts() -> list[dict]:
        return drafts.unfinished()

    @r.get("/templates/drafts/{tid}")
    def read_drafts(tid: str) -> dict:
        return guarded(lambda: drafts.view(tid))

    @r.post("/templates/drafts/{tid}/candidates", status_code=202)
    def add_draft(tid: str, body: AddedDraft) -> dict:
        return guarded(lambda: drafts.add(tid, {"model": body.model, "effort": body.effort}, body.round))

    @r.post("/templates/drafts/{tid}/rounds", status_code=202)
    def start_round(tid: str, body: RoundIn) -> dict:
        def run():
            drafts.new_round(tid, inputs=body.inputs, tags_used=body.tags_used, tags_removed=body.tags_removed,
                             prompt=body.prompt, choices=[c.model_dump() for c in body.choices])
            return drafts.view(tid)
        return guarded(run)

    @r.post("/templates/drafts/{tid}/candidates/{cid}/preview", response_class=HTMLResponse)
    def preview_draft(tid: str, cid: str, body: PreviewIn) -> HTMLResponse:
        return HTMLResponse(guarded(lambda: drafts.preview(
            tid, cid, palette=body.palette, brand_id=body.brand, mode=body.mode, values=body.values,
            product_uri=body.product_uri, token=body.token)))

    @r.post("/templates/drafts/{tid}/candidates/{cid}/keep")
    def keep_draft(tid: str, cid: str) -> dict:
        def run():
            drafts.keep(tid, cid)
            return _state(tid)
        return guarded(run)

    @r.delete("/templates/drafts/{tid}", status_code=204)
    def discard_draft(tid: str) -> None:
        guarded(lambda: drafts.discard(tid))

    @r.get("/model-results")
    def model_results() -> list[dict]:
        return drafts.results()

    class CopyIn(BaseModel):
        brand_id: str
        name: str

    class PromoteIn(BaseModel):
        name: str

    @r.post("/templates/{tid}/copy", status_code=201)
    def make_copy(tid: str, body: CopyIn) -> dict:
        """A draft brand copy of a base template's published revision (ADR 0008 #2)."""
        def run():
            copy = templates.make_copy(tid, body.brand_id, body.name)
            return _state(copy.id)
        return guarded(run)

    @r.post("/templates/{tid}/promote", status_code=201)
    def promote(tid: str, body: PromoteIn) -> dict:
        return guarded(lambda: _state(templates.promote(tid, body.name).id))

    @r.post("/templates/{tid}/dismiss-base-note")
    def dismiss_base_note(tid: str) -> dict:
        return guarded(lambda: tp(templates.dismiss_base_note(tid)))

    @r.post("/templates/{tid}/dismiss-missing-note")
    def dismiss_missing_note(tid: str) -> dict:
        def run():
            svc.dismiss_missing_note(tid)
            return _state(tid)
        return guarded(run)

    @r.post("/import", status_code=201)
    def import_(file: UploadFile = File(...)) -> dict:
        data = file.file.read(30 * 1024 * 1024 + 1)

        def run():
            tpl, message = import_template_with_message(templates, settings, data)
            return {**tp(tpl), **({"message": message} if message else {})}
        return guarded(run)

    @r.get("/templates/{tid}")
    def state(tid: str) -> dict:
        return guarded(lambda: _state(tid))

    @r.post("/templates/{tid}/chat")
    def chat(tid: str, body: ChatIn) -> dict:
        return guarded(lambda: _outcome(svc.edit(
            tid, body.message, body.history, model=svc.model_for(tid, "template_edit", body.model, body.effort))))

    @r.post("/templates/{tid}/suggest")
    def suggest(tid: str, body: ChoiceIn | None = None) -> dict:
        def run():
            body_ = body or ChoiceIn()
            items, cost = svc.suggest(tid, model=svc.model_for(tid, "template_suggest", body_.model, body_.effort))
            return {"suggestions": items, **cost_fields("round_cost", cost),
                    **cost_fields("total_cost", calls.total_for_template(tid))}
        return guarded(run)

    class Accept(ChoiceIn):
        change_request: str

    @r.post("/templates/{tid}/accept")
    def accept(tid: str, body: Accept) -> dict:
        return guarded(lambda: _outcome(svc.accept_suggestion(  # a design change, so the chat's choice (#5)
            tid, body.change_request, model=svc.model_for(tid, "template_edit", body.model, body.effort))))

    @r.put("/templates/{tid}/controls")
    def controls(tid: str, body: ControlsIn) -> dict:
        def run():
            svc.apply_controls(tid, settings=body.settings, max_chars=body.max_chars,
                               product_image_mode=body.product_image_mode, source=body.source)
            return _state(tid)
        return guarded(run)

    @r.post("/templates/{tid}/undo")
    def undo(tid: str) -> dict:
        def run():
            templates.undo(tid)
            return _state(tid)
        return guarded(run)

    @r.post("/templates/{tid}/redo")
    def redo(tid: str) -> dict:
        def run():
            templates.redo(tid)
            return _state(tid)
        return guarded(run)

    class Goto(BaseModel):
        revision_id: str

    @r.post("/templates/{tid}/goto")
    def goto(tid: str, body: Goto) -> dict:
        def run():
            templates.go_to(tid, body.revision_id)
            return _state(tid)
        return guarded(run)

    @r.post("/templates/{tid}/preview", response_class=HTMLResponse)
    def preview(tid: str, body: PreviewIn) -> HTMLResponse:
        html = guarded(lambda: svc.preview_html(tid, palette=body.palette, brand_id=body.brand, mode=body.mode,
                                                values=body.values, product_uri=body.product_uri,
                                                settings=body.settings, token=body.token))
        return HTMLResponse(html)

    @r.post("/templates/{tid}/sample-image")
    def sample_image(tid: str, file: UploadFile = File(...)) -> dict:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)

        def run():
            ext = check_image(data)
            # Named by content: a new image is a new address, so the preview reloads (ADR 0010 #8).
            uri = f"builder/uploads/{tid}-{hashlib.sha256(data).hexdigest()[:16]}{ext}"
            path = settings.media_path(uri)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return {"uri": uri, "url": settings.media_url(uri)}
        templates.get(tid)
        return guarded(run)

    @r.post("/templates/{tid}/checks")
    def checks(tid: str) -> dict:
        def run():
            result, folder = svc.run_checks(tid)
            return _stress(result, folder)
        return guarded(run)

    class SaveIn(BaseModel):
        name: str | None = None
        force: bool = False

    @r.post("/templates/{tid}/save")
    def save(tid: str, body: SaveIn) -> dict:
        def run():
            try:
                tpl, result = svc.save(tid, body.name, body.force)
            except StressFailed as exc:
                _, folder = None, f"builder/stress/{tid}"
                raise HTTPException(422, detail={"message": str(exc), "stress": _stress(exc.result, folder)}) from exc
            drafts.saved(tpl)
            return {"template": tp(tpl, calls.total_for_template(tid)),
                    "stress": _stress(result, f"builder/stress/{tid}")}
        return guarded(run)

    class RenameIn(BaseModel):
        name: str

    @r.post("/templates/{tid}/rename")
    def rename(tid: str, body: RenameIn) -> dict:
        if not body.name.strip():
            raise HTTPException(422, detail="Give the template a name.")
        return guarded(lambda: tp(templates.rename(tid, body.name.strip())))

    @r.post("/templates/{tid}/retire")
    def retire(tid: str) -> dict:
        return guarded(lambda: tp(templates.retire(tid)))

    @r.post("/templates/{tid}/unretire")
    def unretire(tid: str) -> dict:
        return guarded(lambda: tp(templates.unretire(tid)))

    @r.get("/templates/{tid}/export")
    def export(tid: str) -> Response:
        data = guarded(lambda: export_template(templates, settings, tid))
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="template-{tid}.zip"'})

    @r.get("/costs")
    def costs() -> dict:
        names = {t.id: t.name for t in templates.list()}
        per_t = [{**row, "name": names.get(row["template_id"], "(unfinished brief)")} for row in calls.per_template()]
        bnames = {b.id: b.name for b in brands.list()}
        per_b = [{**row, "name": bnames.get(row["brand_id"], row["brand_id"])} for row in calls.per_brand()]
        return {"per_template": per_t, "per_brand": per_b, "per_month": calls.per_month()}

    return r
