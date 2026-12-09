import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from marketing_automations.api.app import create_app
from marketing_automations.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # Real clients/ and templates/, but runs and the DB go to a temp dir.
    return Settings(root=REPO_ROOT, data_dir=tmp_path / "data")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


@pytest.fixture
def product_png() -> bytes:
    """A synthetic 'wallet' photo: brown rounded rectangle on a transparent background."""
    img = Image.new("RGBA", (900, 700), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((50, 100, 850, 600), radius=60, fill=(120, 72, 40, 255))
    draw.rounded_rectangle((90, 140, 810, 560), radius=40, outline=(220, 180, 120, 255), width=6)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
