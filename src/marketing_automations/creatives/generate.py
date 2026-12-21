"""Orchestrates one generation run: validate against the template manifest, compile, render, check, persist.

Deterministic: no AI calls happen here (ADR 0001/0002).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from ..ai.images import InvalidImage, check_image
from ..brand.resolve import load_brand
from ..design.fields import CATALOG
from ..design.models import CANVAS_SIZE, Manifest, TemplateSettings
from ..rendering.renderer import Renderer, RenderError
from ..rendering.validation import validate_render
from ..settings import Settings
from ..storage.brands import BrandRepository
from ..storage.db import RunRecord, RunRepository, VariationRecord
from ..storage.templates import Revision, TemplateRepository
from .compose import creative_document
from .values import validate_values


class InvalidProductImage(InvalidImage):
    pass


class TemplateNotAvailable(Exception):
    """The template does not exist, is retired, or has never been saved."""


class WrongBrand(Exception):
    """A brand copy can only be used for its own brand (ADR 0008 #1)."""


def published_revision(templates: TemplateRepository, template_id: str) -> Revision:
    """The revision creatives are made from; raises TemplateNotAvailable if there is none to use."""
    if not templates.exists(template_id):
        raise TemplateNotAvailable(f"Template '{template_id}' not found")
    tpl, revision = templates.get(template_id), templates.published(template_id)
    if tpl.status != "active" or revision is None:
        raise TemplateNotAvailable(f"Template '{tpl.name}' is not available for generation")
    return revision


def check_template_brand(tpl, brand_id: str) -> None:
    if tpl.brand_id and tpl.brand_id != brand_id:
        raise WrongBrand(f"'{tpl.name}' is a copy for another brand")


class ProductImageMissing(Exception):
    pass


def check_product_image(data: bytes) -> str:
    try:
        return check_image(data)
    except InvalidImage as exc:
        raise InvalidProductImage(str(exc)) from exc


def create_run(
    settings: Settings,
    repo: RunRepository,
    templates: TemplateRepository,
    brands: BrandRepository,
    brand_id: str,
    template_id: str,
    image_bytes: bytes | None,
    variations: list[dict],
    creative_revision_id: str | None = None,
) -> RunRecord:
    # Generation always uses the published revision, so a half-finished edit is never used.
    revision = published_revision(templates, template_id)
    check_template_brand(templates.get(template_id), brand_id)
    manifest = Manifest.model_validate(revision.manifest)
    tsettings = TemplateSettings.model_validate(revision.settings)

    brand = load_brand(brands, settings, brand_id)  # current revision; raises BrandError / BrandNotAvailable
    clean = [validate_values(manifest, tsettings, v) for v in variations]  # raises ValuesInvalid

    wants_image = manifest.field("product_image") is not None and "product_image" not in tsettings.hidden
    ext = None
    if wants_image:
        if image_bytes is None:
            raise ProductImageMissing("This template needs a product image")
        ext = check_product_image(image_bytes)

    created = datetime.now(timezone.utc)
    run_id = f"{created:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    run_uri = f"runs/{run_id}"
    settings.media_path(run_uri).mkdir(parents=True)
    product_uri = None
    if ext:
        product_uri = f"{run_uri}/product{ext}"
        settings.media_path(product_uri).write_bytes(image_bytes)

    records: list[VariationRecord] = []
    with Renderer() as renderer:
        for idx, values in enumerate(clean, start=1):
            html = creative_document(revision, brand, values,
                                     settings.media_path(product_uri) if product_uri else None, "file")
            html_path = settings.media_path(f"{run_uri}/variation_{idx}.html")
            png_uri = f"{run_uri}/variation_{idx}.png"
            html_path.write_text(html, encoding="utf-8")
            try:
                report = renderer.render(html_path, settings.media_path(png_uri), CANVAS_SIZE)
                issues = validate_render(report, settings.media_path(png_uri), CANVAS_SIZE)
                issues = _name_brand_fonts(issues, brand.fonts)
                image = png_uri
            except RenderError as exc:
                issues, image = [str(exc)], None
            records.append(VariationRecord(idx, values, "failed" if issues else "passed", issues, image))

    passed = sum(r.status == "passed" for r in records)
    status = "passed" if passed == len(records) else ("failed" if passed == 0 else "partial")
    run = RunRecord(run_id, brand_id, template_id, revision.id, status, product_uri, created.isoformat(), records,
                    brand_revision_id=brand.revision_id, creative_revision_id=creative_revision_id)
    repo.save(run)
    return run


def _name_brand_fonts(issues: list[str], brand_fonts: dict) -> list[str]:
    """A brand font that makes text overflow fails the variation, and the reason names the font."""
    if not brand_fonts:
        return issues
    names = ", ".join(sorted({f.family for f in brand_fonts.values()}))
    return [
        f"{i} (the brand font {names} may be wider than the template's default font)"
        if "does not fit" in i else i
        for i in issues
    ]
