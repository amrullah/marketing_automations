import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from marketing_automations.api.app import create_app
from marketing_automations.brand.resolve import LoadedBrand, load_brand
from marketing_automations.settings import Settings
from marketing_automations.brand.brand_io import ensure_brand_seeds
from marketing_automations.storage.brands import BrandRepository
from marketing_automations.storage.database import Database

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # Real seeds and prices, but runs, brands and the DB go to a temp dir.
    return Settings(root=REPO_ROOT, data_dir=tmp_path / "data")


@pytest.fixture
def brand_repo(settings: Settings) -> BrandRepository:
    """A brand repository with the committed seed brands (Pinespin) imported, as on first start."""
    repo = BrandRepository(Database(settings.db_path))
    ensure_brand_seeds(repo, settings)
    return repo


@pytest.fixture
def pinespin(brand_repo: BrandRepository, settings: Settings) -> LoadedBrand:
    return load_brand(brand_repo, settings, "pinespin")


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


@pytest.fixture
def live_server(settings: Settings):
    """Serve the app on a local port in a thread, for Playwright. Call with the fake AI answers to replay."""
    import socket
    import threading
    import time

    import uvicorn

    from tests.fakes import FakeBackend

    servers: list[uvicorn.Server] = []

    def start(*answers, **app_options) -> str:  # app_options go to create_app, e.g. removers=[...]
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        backend = app_options.pop("backend", None) or FakeBackend(*answers)
        app = create_app(settings, backend=backend, **app_options)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        while not server.started:
            time.sleep(0.02)
        servers.append(server)
        return f"http://127.0.0.1:{port}"

    yield start
    for server in servers:
        server.should_exit = True
