"""Brand kit HTTP API (ADR 0003 #8, #9). Thin: all logic lives in brand.service and brand.brand_io."""

import logging
from dataclasses import asdict

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from ..ai.backend import AIError, AIRefused
from ..ai.images import MAX_UPLOAD_BYTES, InvalidImage
from ..brand.extract import ExtractionError
from ..brand.media import LOGO_MAX_BYTES, BrandInputError
from ..brand.models import FONT_ROLES
from ..brand.resolve import BrandError, BrandNotAvailable
from ..brand.service import BrandService, resolve_colors
from ..brand.svg import UnsafeSvg
from ..design import fonts
from ..design.colors import CORE_ROLES, DERIVED_ROLES
from ..costs.calls import CallLog
from ..costs.pricing import MissingPrice, cost_fields
from ..rendering.renderer import RenderError
from ..settings import Settings
from ..brand.brand_io import BrandImportError, export_brand, import_brand
from ..storage.brands import Brand, BrandNotFound, BrandRepository, BrandRevision
from ..storage.templates import TemplateNotFound, TemplateRepository

log = logging.getLogger(__name__)
MAX_IMPORT_BYTES = 30 * 1024 * 1024


class ColorsIn(BaseModel):
    colors: dict


class InlineBrand(BaseModel):
    colors: dict
    fonts: dict = {}
    logo_uri: str | None = None


class PreviewIn(BaseModel):
    template_id: str
    brand: InlineBrand


class ExtractIn(BaseModel):
    reference_uri: str
    crop: list[float] | None = None


class SaveIn(BaseModel):
    name: str | None = None
    colors: dict
    fonts: dict = {}
    logo_uri: str | None = None
    reference_uri: str | None = None
    crop: list[float] | None = None
    font_crop: list[float] | None = None
    note: str = ""


class RestoreIn(BaseModel):
    revision_id: str


class RenameIn(BaseModel):
    name: str


def _read(upload: UploadFile, limit: int, what: str) -> bytes:
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, detail=f"The {what} is larger than {limit // (1024 * 1024)} MB")
    return data


def build_brand_router(
    settings: Settings, brands: BrandRepository, templates: TemplateRepository, calls: CallLog, svc: BrandService,
) -> APIRouter:
    r = APIRouter(prefix="/api/brands")

    def guarded(fn):
        """Translate service errors into plain-language HTTP responses; 5xx and AI failures log a traceback."""
        try:
            return fn()
        except (BrandNotFound, BrandNotAvailable) as exc:
            status, detail, trace, err = 404, str(exc) if isinstance(exc, BrandNotAvailable) else "Brand not found", False, exc
        except TemplateNotFound as exc:
            status, detail, trace, err = 404, "Template not found (only saved templates can be previewed)", False, exc
        except MissingPrice as exc:
            status, detail, trace, err = 409, str(exc), False, exc
        except AIRefused as exc:
            status, detail, trace, err = 422, str(exc), False, exc
        except AIError as exc:
            status, detail, trace, err = 502, str(exc), True, exc
        except (BrandInputError, ExtractionError, UnsafeSvg, InvalidImage, BrandImportError) as exc:
            status, detail, trace, err = 422, str(exc), False, exc
        except (BrandError, RenderError) as exc:
            status, detail, trace, err = 500, str(exc), True, exc
        log.log(logging.ERROR if trace else logging.WARNING, "Brand request failed -> HTTP %s: %s: %s",
                status, type(err).__name__, err, exc_info=err if trace else None)
        raise HTTPException(status, detail=detail) from err

    url = settings.media_url

    def _brand(b: Brand) -> dict:
        return {**asdict(b), **cost_fields("cost", calls.total_for_brand(b.id))}

    def _rev(rev: BrandRevision) -> dict:
        ex = rev.extraction or {}
        return {
            "id": rev.id, "parent_id": rev.parent_id, "source": rev.source, "note": rev.note,
            "created_at": rev.created_at, "colors": rev.colors, "fonts": rev.fonts,
            "logo_uri": rev.logo_uri, "logo_url": url(rev.logo_uri),
            "reference_uri": rev.reference_image_uri,
            "reference_url": url(rev.reference_thumb_uri) if rev.reference_thumb_uri else None,
            "crop": ex.get("crop"), "font_crop": ex.get("font_crop"), "extraction": rev.extraction,
        }

    def _state(bid: str) -> dict:
        b = brands.get(bid)
        current = brands.current(bid)
        return {
            "brand": _brand(b), "current": _rev(current) if current else None,
            "history": [{k: v for k, v in _rev(x).items() if k != "extraction"} for x in brands.history(bid)],
            "calls": calls.for_brand(bid),
        }

    def _reference(ref: dict) -> dict:
        return {**ref, "url": url(ref["thumb_uri"])}

    # ---- collection routes (defined before /{bid} so they win; these words are reserved brand ids)
    @r.get("")
    def active_brands() -> list[dict]:
        """Brands the generate form and the builder preview can use."""
        return [{"id": b.id, "name": b.name} for b in brands.list(status="active")]

    @r.get("/all")
    def all_brands() -> list[dict]:
        return [_brand(b) for b in brands.list()]

    @r.get("/meta")
    def meta() -> dict:
        tpls = [{"id": t.id, "name": t.name} for t in templates.list(status="active") if t.published_revision_id]
        return {
            "ai_configured": svc.ai.configured("brand_font_suggest"), "core_roles": list(CORE_ROLES), "derived_roles": list(DERIVED_ROLES),
            "font_roles": list(FONT_ROLES), "fonts": [asdict(f) for f in fonts.catalog().values()],
            "templates": tpls,
        }

    @r.post("/resolve-colors")
    def colors(body: ColorsIn) -> dict:
        return guarded(lambda: resolve_colors(body.colors))

    @r.post("/preview", response_class=HTMLResponse)
    def preview(body: PreviewIn) -> HTMLResponse:
        return HTMLResponse(guarded(lambda: svc.preview_html(
            body.template_id, colors=body.brand.colors, fonts=body.brand.fonts, logo_uri=body.brand.logo_uri)))

    @r.post("/import", status_code=201)
    def import_(file: UploadFile = File(...)) -> dict:
        data = _read(file, MAX_IMPORT_BYTES, "brand file")
        return guarded(lambda: _brand(import_brand(brands, settings, data)))

    @r.post("", status_code=201)
    def create(name: str = Form(...), reference: UploadFile | None = File(None)) -> dict:
        data = _read(reference, MAX_UPLOAD_BYTES, "image") if reference is not None and reference.filename else None

        def run():
            b, ref = svc.create(name, data)
            return {"brand": _brand(b), "reference": _reference(ref) if ref else None}
        return guarded(run)

    # ---- one brand
    @r.get("/{bid}")
    def state(bid: str) -> dict:
        return guarded(lambda: _state(bid))

    @r.post("/{bid}/reference")
    def reference(bid: str, file: UploadFile = File(...)) -> dict:
        data = _read(file, MAX_UPLOAD_BYTES, "image")
        return guarded(lambda: _reference(svc.upload_reference(bid, data)))

    @r.post("/{bid}/extract")
    def extract(bid: str, body: ExtractIn) -> dict:
        return guarded(lambda: svc.extract(bid, body.reference_uri, body.crop))

    @r.post("/{bid}/logo")
    def logo(bid: str, file: UploadFile = File(...)) -> dict:
        data = _read(file, LOGO_MAX_BYTES, "logo")

        def run():
            uri, removed = svc.upload_logo(bid, data)
            return {"uri": uri, "url": url(uri), "removed": removed}
        return guarded(run)

    @r.post("/{bid}/suggest-fonts")
    def suggest_fonts(bid: str, body: ExtractIn) -> dict:
        def run():
            out, cost = svc.suggest_fonts(bid, body.reference_uri, body.crop)
            return {"suggestions": out, **cost_fields("round_cost", cost),
                    **cost_fields("total_cost", calls.total_for_brand(bid))}
        return guarded(run)

    @r.post("/{bid}/save")
    def save(bid: str, body: SaveIn) -> dict:
        def run():
            svc.save(bid, name=body.name, colors=body.colors, fonts=body.fonts, logo_uri=body.logo_uri,
                     reference_uri=body.reference_uri, crop=body.crop, font_crop=body.font_crop, note=body.note)
            return _state(bid)
        return guarded(run)

    @r.post("/{bid}/restore")
    def restore(bid: str, body: RestoreIn) -> dict:
        def run():
            brands.restore(bid, body.revision_id)
            return _state(bid)
        return guarded(run)

    @r.post("/{bid}/rename")
    def rename(bid: str, body: RenameIn) -> dict:
        name = body.name.strip()
        if not name or len(name) > 80:
            raise HTTPException(422, detail="Give the brand a name (up to 80 characters).")
        return guarded(lambda: _brand(brands.rename(bid, name)))

    @r.post("/{bid}/retire")
    def retire(bid: str) -> dict:
        return guarded(lambda: _brand(brands.retire(bid)))

    @r.post("/{bid}/unretire")
    def unretire(bid: str) -> dict:
        return guarded(lambda: _brand(brands.unretire(bid)))

    @r.get("/{bid}/export")
    def export(bid: str) -> Response:
        data = guarded(lambda: export_brand(brands, settings, bid))
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="brand-{bid}.zip"'})

    return r
