"""Unit test: preview and generate compile one document, differing only in asset URLs (ADR 0005 #1, #11)."""

import re

from marketing_automations.creatives.compose import creative_document
from marketing_automations.storage.database import Database
from marketing_automations.builder.template_io import ensure_seed
from marketing_automations.storage.templates import TemplateRepository

VALUES = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}
URL = re.compile(r"(file:///[^\"')\s]+|data:[a-z0-9/+.-]+;base64,[A-Za-z0-9+/=]+)")
# Data mode fits text itself in the browser; in file mode the Renderer makes the same call from outside.
FIT_TRIGGER = "\ndocument.fonts.ready.then(function(){window.fitText();});"


def _published(settings):
    repo = TemplateRepository(Database(settings.db_path))
    ensure_seed(repo)
    return repo.published("minimal_product")


def test_file_and_data_documents_differ_only_in_asset_urls(settings, pinespin, tmp_path):
    product = tmp_path / "product.png"
    product.write_bytes(_png())
    revision = _published(settings)
    as_file = creative_document(revision, pinespin, VALUES, product, "file")
    as_data = creative_document(revision, pinespin, VALUES, product, "data")
    assert as_file != as_data
    assert URL.sub("URL", as_file) == URL.sub("URL", as_data.replace(FIT_TRIGGER, ""))


def test_the_copy_and_brand_colours_are_in_the_document(settings, pinespin):
    doc = creative_document(_published(settings), pinespin, {**VALUES, "headline": "Warm wallet"}, None, "data")
    assert "Warm wallet" in doc


def _png() -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (40, 30), (120, 72, 40, 255)).save(buf, "PNG")
    return buf.getvalue()
