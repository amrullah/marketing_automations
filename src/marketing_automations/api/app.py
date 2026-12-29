import json
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from ..ai.backend import AIBackend
from ..ai.features import FeatureSettings
from ..ai.providers import ProviderBackends
from ..catalogue.price_lists import PriceLists, PublicPriceLists
from ..catalogue.service import Catalogue
from ..costs.calls import CallLog
from ..builder.drafts import DraftService
from ..builder.service import BuilderService
from ..creatives.service import CreativeService
from ..storage.app_settings import AppSettingsRepository
from ..storage.creatives import CreativeRepository
from ..cleanup.local import LocalRemover
from ..cleanup.nobg import NobgRemover
from ..cleanup.removers import BackgroundRemover
from .ai_features import build_ai_features_router
from .brands import build_brand_router
from .catalogue import build_catalogue_router
from .images import build_images_router
from .references import build_references_router
from .creatives import build_creatives_router
from .builder import build_router
from ..brand.resolve import BrandError, BrandNotAvailable
from ..brand.service import BrandService
from ..design.fonts import FONTS_DIR
from ..design.fields import CATALOG
from ..design.models import Manifest, TemplateSettings
from ..rendering.renderer import RenderError
from ..creatives.generate import InvalidProductImage, ProductImageMissing, TemplateNotAvailable, WrongBrand, create_run
from ..creatives.values import ValuesInvalid, form_fields
from ..logging_config import setup_logging
from ..settings import InvalidMediaUri, Settings
from ..brand.brand_io import ensure_brand_seeds
from ..storage.brands import BrandRepository
from ..storage.database import Database
from ..storage.db import RunRecord, RunRepository
from ..storage.drafts import DraftRepository
from ..storage.references import ReferenceRepository
from ..builder.template_io import ensure_seed
from ..storage.templates import TemplateRepository
from .schemas import FieldOut, RunOut, TemplateOut, VariationOut

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class _RevalidatedStaticFiles(StaticFiles):
    """UI files the browser must revalidate on every load, so an update never leaves a stale script running."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


# Only these media folders are served; the database and anything else under media_root never are.
_PUBLIC_MEDIA = {"runs", "templates", "builder", "brands", "creatives", "references"}


def _to_out(run: RunRecord, settings: Settings) -> RunOut:
    url = lambda uri: settings.media_url(uri) if uri else None  # noqa: E731
    return RunOut(
        id=run.id, brand=run.client, template_id=run.template_id, revision_id=run.revision_id,
        brand_revision_id=run.brand_revision_id,
        creative_revision_id=run.creative_revision_id,
        status=run.status, created_at=run.created_at, product_image_url=url(run.product_image),
        variations=[
            VariationOut(index=v.idx, values=v.values, status=v.status, issues=v.issues, image_url=url(v.image))
            for v in run.variations
        ],
    )


def create_app(settings: Settings | None = None, backend: AIBackend | None = None, use_default_backend: bool = True,
               removers: list[BackgroundRemover] | None = None, price_lists: PriceLists | None = None) -> FastAPI:
    settings = settings or Settings.default()
    settings.runs_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.db_path)
    repo = RunRepository(db)
    templates = TemplateRepository(db)
    ensure_seed(templates)
    reference_repo = ReferenceRepository(db)
    brand_repo = BrandRepository(db)
    ensure_brand_seeds(brand_repo, settings)
    calls = CallLog(db)
    app_settings = AppSettingsRepository(db)
    catalogue = Catalogue(db, price_lists or PublicPriceLists())
    catalogue.seed(settings.prices_path)
    features = FeatureSettings(catalogue, app_settings)
    catalogue.used_by = features.used_by
    if backend is None and use_default_backend:
        backend = ProviderBackends(catalogue)
    builder = BuilderService(settings, templates, calls, catalogue, backend, features, brands=brand_repo,
                             app_settings=app_settings)
    brand_svc = BrandService(settings, brand_repo, templates, calls, catalogue, backend, features)

    drafts = DraftService(settings, builder, DraftRepository(db), templates, calls, catalogue)

    app = FastAPI(title="Creative Generator")
    app.state.settings, app.state.db, app.state.templates = settings, db, templates
    app.state.builder, app.state.brands = builder, brand_repo
    app.include_router(build_catalogue_router(catalogue))
    app.include_router(build_ai_features_router(features))
    app.include_router(build_router(settings, templates, calls, builder, brand_repo, reference_repo, drafts))
    app.include_router(build_references_router(settings, reference_repo))
    app.include_router(build_images_router([LocalRemover(), NobgRemover()] if removers is None else removers))
    creative_repo = CreativeRepository(db)
    creative_svc = CreativeService(settings, creative_repo, repo, templates, brand_repo, calls, catalogue, backend,
                                   features)
    app.state.brand_service, app.state.creatives = brand_svc, creative_svc
    app.include_router(build_creatives_router(creative_svc, creative_repo, app_settings,
                                              lambda run: _to_out(run, settings)))
    app.include_router(build_brand_router(settings, brand_repo, templates, calls, brand_svc))

    @app.get("/api/templates", response_model=list[TemplateOut])
    def list_templates(brand_id: str | None = None) -> list[TemplateOut]:
        """Templates the generate form can use: active, published revision only.

        With a brand, that brand's copies come first, then the base templates (ADR 0008 #5).
        """
        if brand_id is not None and not brand_repo.exists(brand_id):
            raise HTTPException(404, detail="Brand not found")
        out, notes = [], templates.notes()
        for t in templates.list_for_generate(brand_id):
            rev = templates.published(t.id)
            if rev is None:
                continue
            manifest, tset = Manifest.model_validate(rev.manifest), TemplateSettings.model_validate(rev.settings)
            out.append(TemplateOut(
                id=t.id, name=t.name, style=t.style, product_image_mode=manifest.product_image_mode,
                fields=[FieldOut(**f.__dict__) for f in form_fields(manifest, tset)],
                brand_id=t.brand_id, **notes[t.id],
            ))
        return out

    @app.post("/api/runs", response_model=RunOut, status_code=201)
    def post_run(
        brand: str = Form("pinespin"),
        template_id: str = Form("minimal_product"),
        variations: str = Form(..., description="JSON list of {field: value} objects"),
        product_image: UploadFile | None = File(None),
    ) -> RunOut:
        try:
            parsed = json.loads(variations)
        except json.JSONDecodeError as exc:
            raise HTTPException(422, detail="variations must be valid JSON") from exc
        if not isinstance(parsed, list) or not all(isinstance(v, dict) for v in parsed):
            raise HTTPException(422, detail="variations must be a list of objects")
        if len(parsed) != 1:  # one creative per draft (ADR 0005 #9)
            raise HTTPException(422, detail="Provide exactly 1 variation")

        data = None
        if product_image is not None and product_image.filename:
            data = product_image.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                raise HTTPException(413, detail="Product image is larger than 15 MB")

        try:
            run = create_run(settings, repo, templates, brand_repo, brand, template_id, data, parsed)
        except (BrandNotAvailable, TemplateNotAvailable) as exc:
            raise HTTPException(404, detail=str(exc)) from exc
        except WrongBrand as exc:
            raise HTTPException(409, detail=str(exc)) from exc
        except ValuesInvalid as exc:
            raise HTTPException(422, detail=exc.errors) from exc
        except (InvalidProductImage, ProductImageMissing) as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except (BrandError, RenderError) as exc:
            raise HTTPException(500, detail=str(exc)) from exc
        return _to_out(run, settings)

    @app.get("/api/runs", response_model=list[RunOut])
    def list_runs() -> list[RunOut]:
        return [_to_out(r, settings) for r in repo.list()]

    @app.get("/api/runs/{run_id}", response_model=RunOut)
    def get_run(run_id: str) -> RunOut:
        run = repo.get(run_id)
        if run is None:
            raise HTTPException(404, detail="Run not found")
        return _to_out(run, settings)

    @app.get("/media/{uri:path}", include_in_schema=False)
    def media(uri: str) -> FileResponse:
        if uri.split("/")[0] not in _PUBLIC_MEDIA:
            raise HTTPException(404)
        try:
            path = settings.media_path(uri).resolve()
        except InvalidMediaUri:
            raise HTTPException(404) from None
        if settings.media_root.resolve() not in path.parents or not path.is_file():
            raise HTTPException(404)
        headers = {"X-Content-Type-Options": "nosniff"}
        if path.suffix.lower() == ".svg":  # defence in depth for uploaded logos (ADR 0003 #7)
            headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return FileResponse(path, headers=headers)

    app.mount("/static", _RevalidatedStaticFiles(directory=_STATIC_DIR), name="static")
    app.mount("/fonts", StaticFiles(directory=FONTS_DIR), name="fonts")  # curated woff2 files, read-only

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    @app.get("/builder", include_in_schema=False)
    def builder_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "builder.html")

    @app.get("/settings", include_in_schema=False)
    def settings_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "settings.html")

    @app.get("/models", include_in_schema=False)
    def models_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "models.html")

    @app.get("/brands", include_in_schema=False)
    def brands_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "brands.html")

    @app.get("/references", include_in_schema=False)
    def references_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "references.html")

    @app.get("/style-guide", include_in_schema=False)
    def style_guide_page() -> FileResponse:
        return FileResponse(_STATIC_DIR / "style-guide.html")

    return app


def get_app() -> FastAPI:
    """uvicorn factory entry point. Reads the provider keys from <project>/.env."""
    load_dotenv(Settings.default().root / ".env")  # real environment variables win over the file
    setup_logging()  # after .env, so LOG_LEVEL can live there
    return create_app()
