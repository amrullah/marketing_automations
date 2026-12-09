import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter, ValidationError

from ..brand.loader import BrandError, ClientNotFound
from ..engine.renderer import RenderError
from ..engine.service import InvalidProductImage, VariationInput, create_run
from ..settings import Settings
from ..storage.db import RunRecord, RunRepository
from .schemas import RunOut, VariationIn, VariationOut

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_VARIATIONS = 3
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_variations_adapter = TypeAdapter(list[VariationIn])


def _to_out(run: RunRecord) -> RunOut:
    base = f"/files/{run.id}"
    return RunOut(
        id=run.id,
        client=run.client,
        template=run.template,
        status=run.status,
        created_at=run.created_at,
        product_image_url=f"{base}/{run.product_image}",
        variations=[
            VariationOut(
                index=v.idx,
                headline=v.headline,
                offer=v.offer,
                cta=v.cta,
                status=v.status,
                issues=v.issues,
                image_url=f"{base}/{v.image}" if v.image else None,
            )
            for v in run.variations
        ],
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.default()
    settings.runs_dir.mkdir(parents=True, exist_ok=True)
    repo = RunRepository(settings.db_path)

    app = FastAPI(title="Creative Pattern Library PoC")
    app.state.settings = settings

    @app.post("/api/runs", response_model=RunOut, status_code=201)
    def post_run(
        client: str = Form("wineskin"),
        variations: str = Form(..., description="JSON list of {headline, offer, cta}"),
        product_image: UploadFile = File(...),
    ) -> RunOut:
        try:
            parsed = _variations_adapter.validate_json(variations)
        except ValidationError as exc:
            raise HTTPException(422, detail=json.loads(exc.json())) from exc
        if not 1 <= len(parsed) <= MAX_VARIATIONS:
            raise HTTPException(422, detail=f"Provide 1 to {MAX_VARIATIONS} variations")

        data = product_image.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, detail="Product image is larger than 15 MB")

        try:
            run = create_run(
                settings,
                repo,
                client,
                data,
                [VariationInput(v.headline, v.offer, v.cta) for v in parsed],
            )
        except ClientNotFound as exc:
            raise HTTPException(404, detail=str(exc)) from exc
        except InvalidProductImage as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except BrandError as exc:
            raise HTTPException(500, detail=str(exc)) from exc
        except RenderError as exc:
            raise HTTPException(500, detail=str(exc)) from exc
        return _to_out(run)

    @app.get("/api/runs", response_model=list[RunOut])
    def list_runs() -> list[RunOut]:
        return [_to_out(r) for r in repo.list()]

    @app.get("/api/runs/{run_id}", response_model=RunOut)
    def get_run(run_id: str) -> RunOut:
        run = repo.get(run_id)
        if run is None:
            raise HTTPException(404, detail="Run not found")
        return _to_out(run)

    # Generated images and uploads. Only run folders are exposed, never the DB.
    app.mount("/files", StaticFiles(directory=settings.runs_dir), name="files")
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    return app


def get_app() -> FastAPI:
    """uvicorn factory entry point."""
    return create_app()
