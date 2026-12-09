"""Orchestrates one generation run: validate input, render each variation, validate, persist."""

import io
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from PIL import Image, UnidentifiedImageError

from ..brand.loader import load_brand
from ..settings import Settings
from ..storage.db import RunRecord, RunRepository, VariationRecord
from .renderer import Renderer, RenderError
from .templates import CANVAS_SIZE, TEMPLATE_ID, render_html
from .validation import validate_render

_EXT_BY_FORMAT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class InvalidProductImage(Exception):
    pass


@dataclass(frozen=True)
class VariationInput:
    headline: str
    offer: str
    cta: str


def check_product_image(data: bytes) -> str:
    """Confirm the upload is a real JPEG/PNG/WEBP image; return its file extension."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
            fmt = img.format
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidProductImage("The uploaded file is not a readable image") from exc
    if fmt not in _EXT_BY_FORMAT:
        raise InvalidProductImage("Product image must be a JPEG, PNG or WEBP file")
    return _EXT_BY_FORMAT[fmt]


def create_run(
    settings: Settings,
    repo: RunRepository,
    client_id: str,
    image_bytes: bytes,
    variations: list[VariationInput],
) -> RunRecord:
    brand = load_brand(client_id, settings.clients_dir)  # raises BrandError / ClientNotFound
    ext = check_product_image(image_bytes)

    created = datetime.now(timezone.utc)
    run_id = f"{created:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    run_dir = settings.runs_dir / run_id
    run_dir.mkdir(parents=True)
    product_name = f"product{ext}"
    product_path = run_dir / product_name
    product_path.write_bytes(image_bytes)

    records: list[VariationRecord] = []
    with Renderer() as renderer:
        for idx, variation in enumerate(variations, start=1):
            html_path = run_dir / f"variation_{idx}.html"
            png_name = f"variation_{idx}.png"
            png_path = run_dir / png_name
            html = render_html(
                settings.templates_dir,
                TEMPLATE_ID,
                {
                    "brand": brand.template_context(),
                    "product_image_uri": product_path.as_uri(),
                    "headline": variation.headline,
                    "offer": variation.offer,
                    "cta": variation.cta,
                },
            )
            html_path.write_text(html, encoding="utf-8")

            try:
                report = renderer.render(html_path, png_path, CANVAS_SIZE)
                issues = validate_render(report, png_path, CANVAS_SIZE)
                image = png_name
            except RenderError as exc:
                issues, image = [str(exc)], None

            records.append(
                VariationRecord(
                    idx=idx,
                    headline=variation.headline,
                    offer=variation.offer,
                    cta=variation.cta,
                    status="failed" if issues else "passed",
                    issues=issues,
                    image=image,
                )
            )

    passed = sum(r.status == "passed" for r in records)
    status = "passed" if passed == len(records) else ("failed" if passed == 0 else "partial")
    run = RunRecord(
        id=run_id,
        client=client_id,
        template=TEMPLATE_ID,
        status=status,
        product_image=product_name,
        created_at=created.isoformat(),
        variations=records,
    )
    repo.save(run)
    return run
