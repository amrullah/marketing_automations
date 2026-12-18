"""Unit tests: the draft creative store (ADR 0004 #4-#5, ADR 0005 #7)."""

import pytest

from marketing_automations.storage.creatives import (
    CreativeClosed, CreativeRepository, NothingToRedo, NothingToUndo,
)
from marketing_automations.storage.database import Database


@pytest.fixture
def repo(tmp_path):
    return CreativeRepository(Database(tmp_path / "db" / "app.db"))


V = {"headline": "A", "cta": "Go"}


def test_create_makes_an_open_draft_with_a_head_revision(repo):
    c = repo.create("pinespin", "minimal_product", V)
    assert c.status == "open" and c.head_revision_id
    head = repo.head(c.id)
    assert head.values == V and head.source == "create" and head.parent_id is None


def test_edits_are_immutable_children_and_noop_edits_add_nothing(repo):
    c = repo.create("b", "t", V)
    first = repo.head(c.id)
    assert repo.add_revision(c.id, "edit", V).id == first.id  # unchanged -> no new revision
    second = repo.add_revision(c.id, "edit", {**V, "cta": "Buy"})
    assert second.parent_id == first.id and repo.revision(first.id).values == V


def test_undo_moves_to_parent_and_redo_to_newest_child(repo):
    c = repo.create("b", "t", V)
    r1 = repo.head(c.id)
    r2 = repo.add_revision(c.id, "edit", {**V, "cta": "B"})
    assert repo.undo(c.id).id == r1.id
    assert repo.redo(c.id).id == r2.id
    repo.undo(c.id)
    r3 = repo.add_revision(c.id, "edit", {**V, "cta": "C"})  # new line of work
    repo.undo(c.id)
    assert repo.redo(c.id).id == r3.id  # newest child, not the older branch


def test_nothing_to_undo_or_redo_raises(repo):
    c = repo.create("b", "t", V)
    with pytest.raises(NothingToUndo):
        repo.undo(c.id)
    with pytest.raises(NothingToRedo):
        repo.redo(c.id)


def test_generated_draft_is_read_only(repo):
    c = repo.create("b", "t", V)
    repo.mark_generated(c.id, "run1")
    assert repo.get(c.id).status == "generated" and repo.get(c.id).run_id == "run1"
    for action in (lambda: repo.add_revision(c.id, "edit", {"headline": "x"}), lambda: repo.undo(c.id),
                   lambda: repo.archive(c.id)):
        with pytest.raises(CreativeClosed):
            action()


def test_copy_starts_an_open_draft_with_the_same_values(repo):
    c = repo.create("b", "t", V, product_image_uri="creatives/x.png")
    repo.mark_generated(c.id, "run1")
    copy = repo.copy(c.id)
    assert copy.status == "open" and copy.copied_from_id == c.id
    head = repo.head(copy.id)
    assert head.values == V and head.source == "copy" and head.product_image_uri == "creatives/x.png"


def test_list_is_newest_edit_first_and_filters_by_status(repo):
    ids = [repo.create("b", "t", V).id for _ in range(3)]
    repo.add_revision(ids[0], "edit", {**V, "cta": "Z"})  # oldest draft edited last
    assert [c.id for c in repo.list("open", 10)] == [ids[0], ids[2], ids[1]]
    assert len(repo.list("open", 2)) == 2
    repo.archive(ids[0])
    assert [c.id for c in repo.list("archived", 10)] == [ids[0]]
    repo.unarchive(ids[0])
    assert ids[0] in [c.id for c in repo.list("open", 10)]


def test_reviews_round_trip_and_latest_ignores_failed(repo):
    c = repo.create("b", "t", V)
    head = repo.head(c.id)
    ok = repo.add_review(c.id, head.id, 7, "ok", {"items": []})
    repo.add_review(c.id, head.id, None, "failed", {"problems": ["x"]})
    assert repo.latest_review(c.id).id == ok.id and repo.get_review(ok.id).result == {"items": []}
