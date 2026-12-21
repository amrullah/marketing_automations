import io
import zipfile

import pytest
from PIL import Image

from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.settings import Settings
from marketing_automations.storage.database import Database
from marketing_automations.storage.migrate import migrate
from marketing_automations.builder.template_io import (
    ImportError_, SEED_ID, ensure_seed, export_template, import_template,
)
from marketing_automations.storage.templates import NothingToUndo, TemplateRepository


@pytest.fixture
def settings(tmp_path):
    return Settings(root=tmp_path, data_dir=tmp_path / "data")


@pytest.fixture
def repo(settings):
    return TemplateRepository(Database(settings.db_path))


def parts():
    p = load_seed_parts()
    return dict(html=p["html"], css=p["css"], settings=p["settings"], manifest=p["manifest"])


def test_revisions_undo_and_branching(repo):
    tpl, r1 = repo.create(name="T", style="minimal_product", source="ai_create", **parts())
    r2 = repo.add_revision(tpl.id, source="ai_edit", **{**parts(), "css": "/*2*/"})
    r3 = repo.add_revision(tpl.id, source="controls", **{**parts(), "css": "/*3*/"})
    assert repo.head(tpl.id).id == r3.id and r3.parent_id == r2.id
    assert repo.undo(tpl.id).id == r2.id
    r4 = repo.add_revision(tpl.id, source="ai_edit", **{**parts(), "css": "/*4*/"})
    assert r4.parent_id == r2.id
    assert {r.id for r in repo.history(tpl.id)} == {r1.id, r2.id, r3.id, r4.id}  # nothing lost
    repo.undo(tpl.id), repo.undo(tpl.id)
    with pytest.raises(NothingToUndo):
        repo.undo(tpl.id)


def test_draft_vs_published(repo):
    tpl, r1 = repo.create(name="T", style="s", source="ai_create", **parts())
    assert tpl.status == "draft" and repo.published(tpl.id) is None
    repo.publish(tpl.id, name="Named")
    r2 = repo.add_revision(tpl.id, source="controls", **{**parts(), "css": "/*x*/"})
    tpl = repo.get(tpl.id)
    assert tpl.status == "active" and tpl.name == "Named" and tpl.has_unpublished_changes
    assert repo.published(tpl.id).id == r1.id  # half-finished edit is not what generation sees
    repo.publish(tpl.id)
    assert repo.published(tpl.id).id == r2.id


def test_rename_retire_duplicate(repo):
    tpl, _ = repo.create(name="T", style="s", source="ai_create", **parts())
    repo.publish(tpl.id)
    assert repo.rename(tpl.id, "New").name == "New"
    assert repo.retire(tpl.id).status == "retired"
    assert [t.id for t in repo.list(status="active")] == []
    assert repo.get(tpl.id)  # retired, not deleted
    dup, _ = repo.duplicate(tpl.id)
    assert dup.id != tpl.id and dup.status == "draft" and dup.name == "New (copy)"
    assert repo.unretire(tpl.id).status == "active"


def test_seed_imported_once_and_active(repo):
    ensure_seed(repo), ensure_seed(repo)
    tpls = repo.list()
    assert [t.id for t in tpls] == [SEED_ID] and tpls[0].status == "active"


def test_export_import_roundtrip(repo, settings):
    ensure_seed(repo)
    imported = import_template(repo, settings, export_template(repo, settings, SEED_ID))
    assert imported.id != SEED_ID and imported.status == "draft"
    a, b = repo.head(SEED_ID), repo.head(imported.id)
    from marketing_automations.builder.models import Manifest, TemplateSettings
    assert (a.html, a.css) == (b.html, b.css)
    assert TemplateSettings.model_validate(a.settings) == TemplateSettings.model_validate(b.settings)
    assert Manifest.model_validate(a.manifest) == Manifest.model_validate(b.manifest)


def test_export_import_keeps_reference_image(repo, settings):
    from marketing_automations.ai.images import save_reference
    ensure_seed(repo)
    buf = io.BytesIO(); Image.new("RGB", (2000, 1000), "red").save(buf, "PNG")
    uri, thumb = save_reference(settings, SEED_ID, buf.getvalue())
    repo.set_reference(SEED_ID, uri, thumb)
    assert max(Image.open(settings.media_path(thumb)).size) == 1024
    imported = import_template(repo, settings, export_template(repo, settings, SEED_ID))
    assert imported.reference_image_uri and settings.media_path(imported.reference_image_uri).is_file()


@pytest.mark.parametrize("mutate", [
    lambda z: z.writestr("template.html", '<div class="canvas"><script>1</script></div>'),  # breaks contract
    lambda z: z.writestr("manifest.json", '{"nope": 1}'),
    lambda z: z.writestr("settings.json", "not json"),
])
def test_import_rejects_bad_files(repo, settings, mutate):
    ensure_seed(repo)
    src = io.BytesIO(export_template(repo, settings, SEED_ID))
    out = io.BytesIO()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w") as zout:
        skip = {"template.html", "manifest.json", "settings.json"}
        for n in zin.namelist():
            zout.writestr(n, zin.read(n))
        mutate(zout)  # duplicate name: last one read wins in zipfile
    with pytest.raises(ImportError_):
        import_template(repo, settings, out.getvalue())


def test_import_rejects_garbage(repo, settings):
    with pytest.raises(ImportError_):
        import_template(repo, settings, b"definitely not a zip")


def test_migrations_idempotent_and_poc_rows_rewritten(tmp_path):
    import sqlite3
    from marketing_automations.storage.migrate import _scripts
    conn = sqlite3.connect(tmp_path / "old.db")
    first = [s for s in _scripts() if s[0] == 1]
    migrate(conn, first)
    conn.execute("INSERT INTO runs VALUES ('r1','pinespin','minimal_product','passed','product.png','t')")
    conn.execute("INSERT INTO variations VALUES ('r1',1,'H','O','C','passed','[]','variation_1.png')")
    conn.commit()
    latest = _scripts()[-1][0]
    assert migrate(conn) == latest and migrate(conn) == latest
    assert conn.execute("SELECT product_image, template_id FROM runs").fetchone() == ("runs/r1/product.png", "minimal_product")
    img, vals = conn.execute("SELECT image, values_json FROM variations").fetchone()
    import json
    assert img == "runs/r1/variation_1.png"
    assert json.loads(vals) == {"headline": "H", "offer": "O", "cta": "C"}


# ---- ADR 0006 #4: drag source, redo, pruning, migration 0005
def _repo(settings):
    from marketing_automations.storage.database import Database
    from marketing_automations.storage.templates import TemplateRepository
    return TemplateRepository(Database(settings.db_path))


def _make(repo):
    return repo.create(name="T", style="minimal_product", source="seed", html="<p/>", css="", settings={}, manifest={})


def _add(repo, tid, i, source="drag"):
    return repo.add_revision(tid, source=source, html="<p/>", css="", settings={"i": i}, manifest={})


def test_drag_source_and_redo_follow_newest_child(settings):
    from marketing_automations.storage.templates import NothingToRedo
    repo = _repo(settings)
    tpl, first = _make(repo)
    a = _add(repo, tpl.id, 1)
    assert repo.can_redo(tpl.id) is False
    repo.undo(tpl.id)
    assert repo.can_redo(tpl.id) is True
    b = _add(repo, tpl.id, 2)            # a new edit after undo: redo follows the new line
    repo.undo(tpl.id)
    assert repo.redo(tpl.id).id == b.id
    with __import__("pytest").raises(NothingToRedo):
        repo.redo(tpl.id)
    assert a.id != b.id


def test_pruning_keeps_100_newest_head_published_and_runs(settings):
    from contextlib import closing
    repo = _repo(settings)
    tpl, first = _make(repo)
    repo.publish(tpl.id)                 # the first revision is the published one: protected
    revs = [_add(repo, tpl.id, i) for i in range(1, 6)]
    with closing(repo._db.connect()) as conn, conn:   # a run used revision 5
        conn.execute("INSERT INTO runs (id, client, template, status, product_image, created_at, template_id, revision_id)"
                     " VALUES ('r1','c','t','passed','p','x',?,?)", (tpl.id, revs[4].id))
    revs += [_add(repo, tpl.id, i) for i in range(6, 126)]
    ids = {r.id for r in repo.history(tpl.id)}
    assert first.id in ids and revs[-1].id in ids and revs[4].id in ids and len(ids) == 102  # 100 newest + published + run
    assert repo.head(tpl.id).id == revs[-1].id
    # children of deleted revisions point to the nearest surviving ancestor (or None)
    survivors = repo.history(tpl.id)
    assert all(r.parent_id is None or r.parent_id in ids for r in survivors)


def test_migration_0005_keeps_rows_and_allows_new_sources(settings):
    repo = _repo(settings)
    tpl, rev = _make(repo)
    assert repo.get_revision(rev.id).source == "seed"
    assert _add(repo, tpl.id, 1, "drag").source == "drag"
