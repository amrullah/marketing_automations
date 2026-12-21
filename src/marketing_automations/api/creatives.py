"""Draft creatives and instant-check settings (ADR 0005 #3, #7)."""

from collections.abc import Callable

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, StrictInt, Field

from ..ai.backend import AIError, AIRefused
from ..brand.resolve import BrandError, BrandNotAvailable
from ..costs.pricing import MissingPrice
from ..creatives.service import CreativeService, ReviewFailed, ReviewNotConfigured, StaleSuggestions
from ..rendering.renderer import RenderError
from ..creatives.generate import InvalidProductImage, ProductImageMissing, TemplateNotAvailable, WrongBrand
from ..creatives.values import ValuesInvalid
from ..storage.app_settings import AppSettingsRepository
from ..storage.creatives import CreativeClosed, CreativeNotFound, CreativeRepository, NothingToRedo, NothingToUndo
from .schemas import RunOut

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
LIMIT = Field(ge=1, le=200)


class NewCreative(BaseModel):
    brand: str
    template_id: str
    values: dict[str, str] = {}
    product_image_uri: str | None = None


class Edit(BaseModel):
    values: dict[str, str]
    product_image_uri: str | None = None


class DraftlessPreview(Edit):
    brand: str
    template_id: str


class Apply(BaseModel):
    review_id: str
    suggestion_ids: list[str]


def _aid(lo: int, hi: int):
    return Field(ge=lo, le=hi)


class LayoutAids(BaseModel):
    """Drag-and-resize aids in canvas px (ADR 0006 #5)."""
    snap_px: StrictInt = _aid(0, 100)
    nudge_px: StrictInt = _aid(1, 100)
    nudge_shift_px: StrictInt = _aid(1, 500)
    min_box_px: StrictInt = _aid(1, 500)
    safe_margin_px: StrictInt = _aid(0, 540)


DEFAULT_AIDS = LayoutAids(snap_px=8, nudge_px=1, nudge_shift_px=10, min_box_px=40, safe_margin_px=40)


class InstantChecks(BaseModel):
    hook_max_words: StrictInt = LIMIT
    cta_max_words: StrictInt = LIMIT
    total_max_words: StrictInt = LIMIT


DEFAULT_CHECKS = InstantChecks(hook_max_words=7, cta_max_words=3, total_max_words=20)

_ERRORS: list[tuple[type, int]] = [
    (CreativeNotFound, 404), (BrandNotAvailable, 404), (TemplateNotAvailable, 404),
    (CreativeClosed, 409), (WrongBrand, 409), (NothingToUndo, 409), (NothingToRedo, 409), (StaleSuggestions, 409),
    (ValuesInvalid, 422), (InvalidProductImage, 422), (ProductImageMissing, 422),
    (ReviewFailed, 502), (AIError, 502), (AIRefused, 502), (ReviewNotConfigured, 503), (MissingPrice, 503),
    (BrandError, 500), (RenderError, 500),
]


def _raise(exc: Exception) -> None:
    for kind, status in _ERRORS:
        if isinstance(exc, kind):
            detail = exc.errors if isinstance(exc, ValuesInvalid) else str(exc)
            raise HTTPException(status, detail=detail) from exc
    raise exc


def build_creatives_router(
    service: CreativeService, repo: CreativeRepository, app_settings: AppSettingsRepository,
    run_out: Callable,
) -> APIRouter:
    router = APIRouter()

    def guarded(fn):
        try:
            return fn()
        except Exception as exc:  # mapped to an HTTP status, or re-raised if unexpected
            _raise(exc)

    # ---- settings
    @router.get("/api/settings/instant-checks")
    def get_checks() -> dict:
        stored = app_settings.get("instant_checks") or {}
        return {**DEFAULT_CHECKS.model_dump(), **stored}

    @router.put("/api/settings/instant-checks")
    def put_checks(body: InstantChecks) -> dict:
        app_settings.set("instant_checks", body.model_dump())
        return body.model_dump()

    @router.get("/api/settings/layout-aids")
    def get_aids() -> dict:
        return {**DEFAULT_AIDS.model_dump(), **(app_settings.get("layout_aids") or {})}

    @router.put("/api/settings/layout-aids")
    def put_aids(body: LayoutAids) -> dict:
        app_settings.set("layout_aids", body.model_dump())
        return body.model_dump()

    # ---- drafts
    @router.post("/api/creatives", status_code=201)
    def create(body: NewCreative) -> dict:
        def go():
            c = service.start(body.brand, body.template_id, body.values, body.product_image_uri)
            return service.describe(c.id)
        return guarded(go)

    @router.get("/api/creatives")
    def list_creatives(status: str = "open", limit: int = 10) -> list[dict]:
        if status not in ("open", "archived", "generated"):
            raise HTTPException(422, detail="status must be open, archived or generated")
        return [{"id": c.id, "brand": c.brand_id, "template_id": c.template_id, "status": c.status,
                 "updated_at": c.updated_at, "headline": repo.head(c.id).values.get("headline", "")}
                for c in repo.list(status, max(1, min(limit, 100)))]

    @router.get("/api/creatives/{cid}")
    def get(cid: str) -> dict:
        return guarded(lambda: service.describe(cid))

    @router.post("/api/creatives/{cid}/revisions")
    def save(cid: str, body: Edit) -> dict:
        def go():
            service.save(cid, body.values, body.product_image_uri if body.product_image_uri else ...)
            return service.describe(cid)
        return guarded(go)

    @router.post("/api/creatives/{cid}/product-image")
    def product_image(cid: str, product_image: UploadFile = File(...)) -> dict:
        data = product_image.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, detail="Product image is larger than 15 MB")

        def go():
            service.set_product_image(cid, data)
            return service.describe(cid)
        return guarded(go)

    def move(action: str):
        def go(cid: str) -> dict:
            def run():
                getattr(repo, action)(cid)
                return service.describe(cid)
            return guarded(run)
        return go

    for action in ("undo", "redo", "archive", "unarchive"):
        router.post(f"/api/creatives/{{cid}}/{action}")(move(action))

    @router.post("/api/creatives/{cid}/copy", status_code=201)
    def copy(cid: str) -> dict:
        return guarded(lambda: service.describe(repo.copy(cid).id))

    @router.post("/api/creatives/preview", response_class=HTMLResponse)
    def preview_without_draft(body: DraftlessPreview) -> HTMLResponse:
        return HTMLResponse(guarded(lambda: service.preview_for(body.brand, body.template_id, body.values, body.product_image_uri)))

    @router.post("/api/creatives/{cid}/preview", response_class=HTMLResponse)
    def preview(cid: str, body: Edit) -> HTMLResponse:
        return HTMLResponse(guarded(lambda: service.preview(cid, body.values, body.product_image_uri)))

    @router.post("/api/creatives/{cid}/review")
    def review(cid: str) -> dict:
        return guarded(lambda: service.review(cid))

    @router.post("/api/creatives/{cid}/apply")
    def apply(cid: str, body: Apply) -> dict:
        def go():
            service.apply(cid, body.review_id, body.suggestion_ids)
            return service.describe(cid)
        return guarded(go)

    @router.post("/api/creatives/{cid}/generate", status_code=201, response_model=RunOut)
    def generate(cid: str) -> RunOut:
        return guarded(lambda: run_out(service.generate(cid)))

    return router
