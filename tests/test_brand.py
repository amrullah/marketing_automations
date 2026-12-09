import json
import shutil
from pathlib import Path

import pytest

from marketing_automations.brand.loader import BrandError, ClientNotFound, load_brand
from tests.conftest import REPO_ROOT


def test_loads_wineskin():
    loaded = load_brand("wineskin", REPO_ROOT / "clients")
    assert loaded.brand.name == "Wineskin"
    assert loaded.logo_uri.startswith("file://")
    assert loaded.template_context()["colors"]["background"] == "#F4EBDD"


@pytest.mark.parametrize("bad_id", ["../wineskin", "Wine Skin", "", "a/b"])
def test_rejects_unsafe_client_ids(bad_id):
    with pytest.raises(ClientNotFound):
        load_brand(bad_id, REPO_ROOT / "clients")


def test_unknown_client():
    with pytest.raises(ClientNotFound):
        load_brand("nope", REPO_ROOT / "clients")


@pytest.fixture
def brand_copy(tmp_path: Path) -> Path:
    shutil.copytree(REPO_ROOT / "clients" / "wineskin", tmp_path / "acme")
    return tmp_path


def _edit(clients: Path, **changes):
    path = clients / "acme" / "brand.json"
    data = json.loads(path.read_text())
    data.update(changes)
    path.write_text(json.dumps(data))


def test_missing_logo_fails_clearly(brand_copy):
    _edit(brand_copy, logo="missing.svg")
    with pytest.raises(BrandError, match="logo"):
        load_brand("acme", brand_copy)


def test_logo_path_cannot_escape_assets(brand_copy):
    _edit(brand_copy, logo="../brand.json")
    with pytest.raises(BrandError, match="escapes"):
        load_brand("acme", brand_copy)


def test_invalid_hex_colour(brand_copy):
    data = json.loads((brand_copy / "acme" / "brand.json").read_text())
    data["colors"]["accent"] = "red"
    _edit(brand_copy, colors=data["colors"])
    with pytest.raises(BrandError, match="hex"):
        load_brand("acme", brand_copy)


def test_missing_font_file_fails(brand_copy):
    fonts = {
        "heading": {"family": "X", "file": "nope.ttf"},
        "body": {"family": "Y"},
    }
    _edit(brand_copy, fonts=fonts)
    with pytest.raises(BrandError, match="font"):
        load_brand("acme", brand_copy)
