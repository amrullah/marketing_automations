"""Reference library storage units (ADR 0007): repository rules, helpers and the 0005 -> 0006 migration."""

import sqlite3

import pytest

from marketing_automations.storage.database import Database
from marketing_automations.storage.migrate import MIGRATIONS_DIR, migrate
from marketing_automations.storage.references import (
    DEFAULT_NAME, ReferenceInvalid, ReferenceNotFound, ReferenceRepository, check_source_url, content_hash,
    default_name, normalise_tags,
)
from marketing_automations.storage.templates import TemplateRepository


@pytest.fixture
def db(settings):
    return Database(settings.db_path)


@pytest.fixture
def repo(db):
    return ReferenceRepository(db)


def add(repo, n=1, name=None):
    return repo.create(reference_id=f"r{n}", name=name or f"Ref {n}", digest=content_hash(bytes([n])),
                       image_uri=f"references/r{n}/original.png", ai_uri=f"references/r{n}/ai.png",
                       thumb_uri=f"references/r{n}/thumb.jpg")


def add_template(db, name="T", reference_id=None, publish=True):
    t = TemplateRepository(db)
    tpl, _ = t.create(name=name, style="minimal_product", source="ai_create", html="<p></p>", css="", settings={},
                      manifest={}, reference_id=reference_id)
    if publish:
        t.publish(tpl.id)
    return t, tpl


def test_hash_is_unique(repo):
    add(repo, 1)
    with pytest.raises(sqlite3.IntegrityError):
        repo.create(reference_id="other", name="Dup", digest=content_hash(bytes([1])), image_uri="a", ai_uri="b",
                    thumb_uri="c")
    assert repo.by_hash(content_hash(bytes([1]))).id == "r1" and repo.by_hash("nope") is None


def test_tags_are_normalised_deduplicated_and_replaced(repo):
    add(repo)
    assert normalise_tags(["SaaS", " saas ", "Home   Decor", "", "  "]) == ["home decor", "saas"]
    assert repo.update("r1", {"tags": ["SaaS", "Home   Decor"]}).tags == ["home decor", "saas"]
    assert repo.update("r1", {"tags": ["saas"]}).tags == ["saas"]
    assert repo.tag_counts() == [{"text": "saas", "count": 1}]  # an unused tag is never listed


def test_tag_limits(repo):
    with pytest.raises(ReferenceInvalid):
        normalise_tags([f"t{i}" for i in range(11)])
    with pytest.raises(ReferenceInvalid):
        normalise_tags(["x" * 31])


def test_update_only_touches_what_is_sent_and_validates(repo):
    add(repo)
    repo.update("r1", {"note": "n", "source_url": "https://a.example/x"})
    kept = repo.update("r1", {"name": "  New   name "})
    assert (kept.name, kept.note, kept.source_url) == ("New name", "n", "https://a.example/x")
    with pytest.raises(ReferenceInvalid):
        repo.update("r1", {"name": "   "})
    with pytest.raises(ReferenceInvalid):
        repo.update("r1", {"source_url": "ftp://x"})
    assert repo.update("r1", {"source_url": "", "note": ""}).source_url is None
    with pytest.raises(ReferenceNotFound):
        repo.update("missing", {"name": "x"})


def test_retire_restore_and_listing(repo):
    add(repo, 1), add(repo, 2)
    assert [r.id for r in repo.list()] == ["r2", "r1"]  # newest first
    repo.set_status("r1", "retired")
    assert [r.id for r in repo.list()] == ["r2"]
    assert {r.id for r in repo.list(include_retired=True)} == {"r1", "r2"}
    assert repo.set_status("r1", "active").status == "active"


def test_made_from_lists_only_published_templates_and_includes_retired_ones(db, repo):
    add(repo)
    t, published = add_template(db, "Published", "r1")
    add_template(db, "Draft", "r1", publish=False)
    add_template(db, "Unlinked", None)
    t.retire(published.id)
    assert [(x["name"], x["status"]) for x in repo.templates_made_from("r1")] == [("Published", "retired")]
    assert repo.get("r1").template_count == 1


def test_default_name_rule():
    assert default_name("Summer_sale-ad.png") == "Summer sale ad"
    assert default_name("../x/y/IMG 01.jpeg") == "IMG 01"
    assert default_name("___.png") == DEFAULT_NAME and default_name(None) == DEFAULT_NAME
    assert len(default_name("a" * 200 + ".png")) == 80


def test_source_url_only_allows_http_and_https():
    assert check_source_url(" https://pinterest.com/pin/1 ") == "https://pinterest.com/pin/1"
    assert check_source_url(None) is None and check_source_url("  ") is None
    for bad in ("javascript:alert(1)", "pinterest.com/pin", "file:///etc/passwd"):
        with pytest.raises(ReferenceInvalid):
            check_source_url(bad)


def test_migration_0006_keeps_existing_templates(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.row_factory = sqlite3.Row
    old = [(v, p) for v, p in sorted((int(p.name[:4]), p) for p in MIGRATIONS_DIR.glob("*.sql")) if v <= 5]
    assert migrate(conn, old) == 5
    conn.execute("INSERT INTO templates (id, name, style, status, head_revision_id, published_revision_id,"
                 " reference_image_uri, reference_thumb_uri, created_at, updated_at)"
                 " VALUES ('t1','Old','minimal_product','active',NULL,NULL,'templates/t1/reference.png',"
                 "'templates/t1/reference_small.png','now','now')")
    conn.commit()
    assert migrate(conn) >= 6
    row = conn.execute("SELECT * FROM templates WHERE id = 't1'").fetchone()
    assert row["name"] == "Old" and row["reference_id"] is None
    assert row["reference_image_uri"] == "templates/t1/reference.png"
