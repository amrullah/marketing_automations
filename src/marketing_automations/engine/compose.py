"""The one place a creative's HTML document is built, so the preview and the generated image share it (ADR 0005 #1).

Preview calls it with asset_mode="data"; generation and review with "file". Nothing else may differ.
"""

from pathlib import Path

from ..brand.resolve import LoadedBrand
from ..builder.compiler import CompileInput, compile_document
from ..builder.models import TemplateSettings
from ..storage.templates import Revision


def creative_document(
    revision: Revision, brand: LoadedBrand, values: dict[str, str], product_image: Path | None, asset_mode: str,
) -> str:
    return compile_document(CompileInput(
        html=revision.html, css=revision.css, settings=TemplateSettings.model_validate(revision.settings),
        values=values, colors=brand.color_set(), product_image=product_image, logo=brand.logo_path,
        brand_fonts=brand.fonts, asset_mode=asset_mode,
    ))
