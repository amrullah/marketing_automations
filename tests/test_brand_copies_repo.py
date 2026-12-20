"""Unit tests for brand copies in TemplateRepository (ADR 0008 #1-#6)."""

import sqlite3

import pytest

from marketing_automations.settings import Settings
from marketing_automations.storage.brands import BrandRepository
from marketing_automations.storage.database import Database
from marketing_automations.storage.templates import CopyError, TemplateNotFound, TemplateRepository
from tests.test_templates_repo import parts


@pytest.fixture
def settings(tmp_path):
    return Settings(root=tmp_path, data_dir=tmp_path / "data")


@pytest.fixture
def db(settings):
    return Database(settings.db_path)


@pytest.fixture
def repo(db):
    return TemplateRepository(db)


@pytest.fixture
def brands(db):
    b = BrandRepository(db)
    b.create_draft("Acme", "acme")
    b.add_revision("acme", source="create", colors={}, fonts={}, logo_uri="x")
    return b


@pytest.fixture
def base(repo):
    t, _ = repo.create(name="Wallet", style="s", source="ai_create", **parts())
    repo.publish(t.id)
    return repo.get(t.id)


def test_make_copy_uses_the_published_revision_and_sets_links(repo, brands, base):
    repo.add_revision(base.id, source="controls", **{**parts(), "css": "/*unsaved*/"})  # unsaved base edit
    c = repo.make_copy(base.id, "acme", "Wallet – Acme")
    assert (c.brand_id, c.base_template_id, c.status) == ("acme", base.id, "draft")
    assert c.base_revision_id == c.base_seen_revision_id == base.published_revision_id
    head = repo.head(c.id)
    assert head.source == "copy" and "unsaved" not in head.css and "Wallet" in head.note


def test_copy_inherits_reference_and_style(repo, brands):
    t, _ = repo.create(name="W", style="sty", source="ai_create", reference_image_uri="u", reference_thumb_uri="t",
                       **parts())
    repo.publish(t.id)
    c = repo.make_copy(t.id, "acme", "c")
    assert c.style == "sty" and c.reference_image_uri == "u" and c.reference_thumb_uri == "t"


@pytest.mark.parametrize("what", ["draft_base", "retired_base", "copy_base", "unknown_brand", "retired_brand",
                                  "empty_name"])
def test_make_copy_rules(repo, brands, base, what):
    brand, name, src = "acme", "n", base.id
    if what == "draft_base":
        src = repo.create(name="D", style="s", source="ai_create", **parts())[0].id
    elif what == "retired_base":
        repo.retire(base.id)
    elif what == "copy_base":
        src = repo.make_copy(base.id, "acme", "c").id
    elif what == "unknown_brand":
        brand = "nope"
    elif what == "retired_brand":
        brands.retire("acme")
    else:
        name = "  "
    with pytest.raises(CopyError):
        repo.make_copy(src, brand, name)


def test_make_copy_unknown_base(repo, brands):
    with pytest.raises(TemplateNotFound):
        repo.make_copy("nope", "acme", "n")


def test_duplicate_of_a_copy_is_rejected_but_base_duplicate_is_unchanged(repo, brands, base):
    c = repo.make_copy(base.id, "acme", "c")
    with pytest.raises(CopyError):
        repo.duplicate(c.id)
    assert repo.duplicate(base.id)[0].brand_id is None


def test_notes_are_derived(repo, brands, base):
    c = repo.make_copy(base.id, "acme", "c")
    assert repo.notes()[c.id] == {"kind": "copy", "brand_name": "Acme", "base_name": "Wallet",
                                  "base_changed": False, "base_retired": False}
    assert repo.notes()[base.id]["kind"] == "base"
    repo.add_revision(base.id, source="controls", **{**parts(), "css": "/*2*/"})
    assert repo.notes()[c.id]["base_changed"] is False  # unpublished base edits do not count
    repo.publish(base.id)
    assert repo.notes()[c.id]["base_changed"] is True
    repo.retire(base.id)
    assert repo.notes()[c.id]["base_retired"] is True
    repo.rename(base.id, "Renamed")
    assert repo.notes()[c.id]["base_name"] == "Renamed"


def test_dismiss_moves_seen_only_and_creates_no_revision(repo, brands, base):
    c = repo.make_copy(base.id, "acme", "c")
    repo.add_revision(base.id, source="controls", **{**parts(), "css": "/*2*/"})
    repo.publish(base.id)
    before = repo.get(c.id)
    after = repo.dismiss_base_note(c.id)
    assert after.base_seen_revision_id == repo.get(base.id).published_revision_id
    assert after.base_revision_id == before.base_revision_id and after.updated_at == before.updated_at
    assert len(repo.history(c.id)) == 1
    with pytest.raises(CopyError):
        repo.dismiss_base_note(base.id)


def test_promote_creates_an_unlinked_draft_base(repo, brands, base):
    c = repo.make_copy(base.id, "acme", "c")
    repo.publish(c.id)
    p = repo.promote(c.id, "Shared")
    assert (p.brand_id, p.base_template_id, p.status, p.name) == (None, None, "draft", "Shared")
    assert repo.head(p.id).source == "promote" and "Acme" in repo.head(p.id).note
    assert repo.get(c.id).brand_id == "acme"
    with pytest.raises(CopyError):
        repo.promote(base.id, "x")


def test_list_for_brand_puts_active_copies_first_then_bases(repo, brands, base):
    c1 = repo.make_copy(base.id, "acme", "c1"); repo.publish(c1.id)
    c2 = repo.make_copy(base.id, "acme", "c2"); repo.publish(c2.id)
    repo.make_copy(base.id, "acme", "draft")  # not published: hidden
    out = [t.id for t in repo.list_for_generate("acme")]
    assert out[:2] == [c2.id, c1.id] and out[2:] == [base.id]
    assert [t.id for t in repo.list_for_generate(None)] == [base.id]
    brands.retire("acme")
    assert [t.id for t in repo.list_for_generate("acme")] == [base.id]


def test_migration_keeps_existing_templates_as_base(tmp_path):
    from marketing_automations.storage.migrate import _scripts, migrate
    conn = sqlite3.connect(tmp_path / "old.db")
    migrate(conn, [s for s in _scripts() if s[0] <= 6])
    conn.execute("INSERT INTO templates (id,name,style,status,created_at,updated_at) VALUES ('old','O','s','draft','n','n')")
    conn.commit()
    assert migrate(conn) >= 7
    assert conn.execute("SELECT brand_id, base_template_id FROM templates WHERE id='old'").fetchone() == (None, None)
