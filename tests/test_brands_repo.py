"""Brand storage (ADR 0003 #1, #2, #9): slug ids, immutable revisions, restore, seed, migration, export/import."""

import io
import json
import sqlite3
import zipfile

import pytest

from marketing_automations.builder.colors import resolve
from marketing_automations.storage.brand_io import BrandImportError, export_brand, import_brand
from marketing_automations.storage.brands import BrandNotFound, slugify
from marketing_automations.storage.migrate import _scripts, migrate

COLORS = {"primary": "#0F7C80", "secondary": "#E4ECF5", "accent": "#F2C14E", "background": "#FFFFFF",
          "text": "#1B1B1F", "overrides": {}}
LOGO = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'


@pytest.mark.parametrize("name,slug", [
    ("Pinespin", "pinespin"), ("Café Nero & Co.", "cafe-nero-co"), ("  ", "brand"), ("日本", "brand"),
    ("A" * 60, "a" * 40),
])
def test_slugify(name, slug):
    assert slugify(name) == slug


def test_ids_are_unique_never_reserved_and_never_change(brand_repo):
    a = brand_repo.create_draft("Acme")
    b = brand_repo.create_draft("ACME!")
    assert (a.id, b.id) == ("acme", "acme-2")
    assert brand_repo.create_draft("Meta").id == "meta-2"  # 'meta' is an API route
    brand_repo.rename("acme", "Acme Worldwide")
    assert brand_repo.get("acme").name == "Acme Worldwide"


def test_draft_then_revisions_restore_and_history(brand_repo):
    d = brand_repo.create_draft("Acme")
    assert d.status == "draft" and d.current_revision_id is None and brand_repo.current("acme") is None
    r1 = brand_repo.add_revision("acme", source="create", colors=COLORS, fonts={"heading": None, "body": None},
                                 logo_uri="brands/acme/logo-1.svg", note="first")
    assert brand_repo.get("acme").status == "active" and r1.parent_id is None
    r2 = brand_repo.add_revision("acme", source="edit", colors={**COLORS, "primary": "#000000"},
                                 fonts={"heading": "inter", "body": None}, logo_uri="brands/acme/logo-1.svg")
    assert r2.parent_id == r1.id and brand_repo.current("acme").colors["primary"] == "#000000"

    r3 = brand_repo.restore("acme", r1.id)
    assert r3.source == "restore" and r3.parent_id == r2.id and r3.colors == r1.colors
    assert [r.id for r in brand_repo.history("acme")] == [r3.id, r2.id, r1.id]  # nothing rewritten
    assert brand_repo.get_revision(r2.id).colors["primary"] == "#000000"  # old revisions are immutable


def test_restore_rejects_another_brands_revision(brand_repo):
    other = brand_repo.current("pinespin")
    brand_repo.create_draft("Acme")
    with pytest.raises(BrandNotFound):
        brand_repo.restore("acme", other.id)


def test_retire_and_unretire(brand_repo):
    brand_repo.retire("pinespin")
    assert [b.id for b in brand_repo.list(status="active")] == []
    assert brand_repo.unretire("pinespin").status == "active"
    brand_repo.create_draft("Half done")
    brand_repo.retire("half-done")
    assert brand_repo.unretire("half-done").status == "draft"


def test_pinespin_seed_keeps_its_look(brand_repo, settings, pinespin):
    """Imported once with source 'seed'; resolves to the same colours the old clients/ brand.json gave."""
    rev = brand_repo.current("pinespin")
    assert rev.source == "seed" and rev.fonts == {"heading": None, "body": None}
    old = {"primary": "#2B1B12", "secondary": "#EADBC6", "accent": "#8A4B2A", "background": "#F4EBDD", "text": "#2B1B12"}
    expected = resolve(old, {"surface": "#EADBC6", "muted_text": "#6B5646", "on_primary": "#F4EBDD"}).colors
    assert pinespin.color_set().colors == expected
    assert pinespin.logo_path.read_bytes().startswith(b"<svg") and "brands/pinespin/logo-" in rev.logo_uri
    from marketing_automations.storage.brand_io import ensure_brand_seeds
    ensure_brand_seeds(brand_repo, settings)  # idempotent: no second revision
    assert len(brand_repo.history("pinespin")) == 1


def test_migration_0003_adds_brands_and_leaves_old_runs_unknown(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    migrate(conn, [s for s in _scripts() if s[0] <= 2])
    conn.execute("INSERT INTO runs (id, client, template, status, product_image, created_at, template_id, revision_id)"
                 " VALUES ('r1','pinespin','minimal_product','passed','','t','minimal_product','rev1')")
    conn.commit()
    assert migrate(conn) == _scripts()[-1][0]
    assert conn.execute("SELECT client, brand_revision_id FROM runs").fetchone() == ("pinespin", None)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"brands", "brand_revisions"} <= tables


# ---------------------------------------------------------------- export / import

def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _brand_json(**over) -> str:
    return json.dumps({"format": 1, "name": "Acme", "colors": COLORS, "fonts": {"heading": "inter", "body": None},
                       **over})


def test_export_import_round_trip_creates_a_new_brand(brand_repo, settings):
    data = export_brand(brand_repo, settings, "pinespin")
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert set(names) == {"brand.json", "logo.svg"}
    imported = import_brand(brand_repo, settings, data)
    assert imported.id == "pinespin-2" and imported.name == "Pinespin" and imported.status == "active"
    a, b = brand_repo.current("pinespin"), brand_repo.current("pinespin-2")
    assert b.source == "import" and a.colors == b.colors and a.fonts == b.fonts
    assert b.logo_uri.startswith("brands/pinespin-2/logo-")
    assert len(brand_repo.history("pinespin")) == 1  # never overwritten


def test_import_with_reference_image(brand_repo, settings, product_png):
    b = import_brand(brand_repo, settings, _zip({"brand.json": _brand_json(), "logo.svg": LOGO,
                                                 "reference.png": product_png}))
    rev = brand_repo.current(b.id)
    assert rev.reference_image_uri.startswith(f"brands/{b.id}/reference-")
    assert settings.media_path(rev.reference_thumb_uri).is_file()
    assert rev.fonts == {"heading": "inter", "body": None}


@pytest.mark.parametrize("files,match", [
    ({"brand.json": _brand_json(fonts={"heading": {"family": "X", "file": "x.ttf"}}), "logo.svg": LOGO},
     "font files are not supported"),
    ({"brand.json": _brand_json(fonts={"heading": "comic-sans"}), "logo.svg": LOGO}, "comic-sans"),
    ({"brand.json": _brand_json(colors={**COLORS, "overrides": {"primary": "#000000"}}), "logo.svg": LOGO},
     "derived roles"),
    ({"brand.json": _brand_json(colors={**COLORS, "accent": "orange"}), "logo.svg": LOGO}, "hex"),
    ({"brand.json": _brand_json()}, "no logo"),
    ({"brand.json": _brand_json(format=2), "logo.svg": LOGO}, "version"),
    ({"brand.json": _brand_json(), "logo.svg": b'<!DOCTYPE x [<!ENTITY a "b">]><svg/>'}, "entity"),
    ({"brand.json": _brand_json(), "logo.png": b"not a png"}, "not a readable image"),
    ({"logo.svg": LOGO}, "Not a valid brand file"),
])
def test_import_rejects_bad_files_and_creates_nothing(brand_repo, settings, files, match):
    before = [b.id for b in brand_repo.list()]
    with pytest.raises(BrandImportError, match=match):
        import_brand(brand_repo, settings, _zip(files))
    assert [b.id for b in brand_repo.list()] == before


def test_import_rejects_non_zip(brand_repo, settings):
    with pytest.raises(BrandImportError):
        import_brand(brand_repo, settings, b"plain text")


def test_import_sanitises_svg_again(brand_repo, settings):
    evil = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><rect/></svg>'
    b = import_brand(brand_repo, settings, _zip({"brand.json": _brand_json(), "logo.svg": evil}))
    assert b"script" not in settings.media_path(brand_repo.current(b.id).logo_uri).read_bytes()
