"""Unit tests: review validation (ADR 0005 #5), mismatch report (#7) and outcome recording (ADR 0004 #6)."""

from marketing_automations.builder.models import Manifest, TemplateSettings
from marketing_automations.creatives.rules import (
    RUBRIC_KEYS, classify_outcome, mismatch_report, number_suggestions, validate_review,
)
from marketing_automations.creatives.values import FormField, form_fields
from tests.fakes import review_answer

FIELDS = {
    "headline": FormField("headline", "Headline", "text", True, 20),
    "cta": FormField("cta", "Call to action", "text", True, 10),
}
VALUES = {"headline": "Fresh roast", "cta": "Shop now"}


def test_a_complete_review_is_valid():
    assert validate_review(review_answer(hook=[("headline", "Roast, reborn")]), FIELDS, VALUES) == []


def test_review_must_have_exactly_the_five_items_once():
    data = review_answer()
    data["items"].pop()
    assert any("exactly" in p for p in validate_review(data, FIELDS, VALUES))
    dup = review_answer()
    dup["items"][1]["key"] = "hook"
    assert validate_review(dup, FIELDS, VALUES)
    assert validate_review({"nope": 1}, FIELDS, VALUES)


def test_suggestions_must_name_a_shown_text_field_within_max_and_differ():
    assert validate_review(review_answer(hook=[("price", "x")]), FIELDS, VALUES)  # not a field
    assert validate_review(review_answer(hook=[("headline", "x" * 21)]), FIELDS, VALUES)  # over max_chars
    assert validate_review(review_answer(hook=[("headline", "Fresh roast")]), FIELDS, VALUES)  # same as now
    assert validate_review(review_answer(hook=[("headline", "")]), FIELDS, VALUES)  # empty


def test_numbering_gives_stable_ids_and_the_server_fills_current():
    items = number_suggestions(review_answer(hook=[("headline", "A"), ("headline", "B")], cta=[("cta", "Go")]), VALUES)
    assert [i["key"] for i in items] == list(RUBRIC_KEYS)
    assert [s["id"] for i in items for s in i["suggestions"]] == ["hook.0", "hook.1", "cta.0"]
    assert items[0]["suggestions"][0]["current"] == "Fresh roast"


def test_outcome_is_kept_undone_or_edited_after_applying():
    assert classify_outcome("New", before="Old", suggested="New") == "kept"
    assert classify_outcome("Old", before="Old", suggested="New") == "undone"
    assert classify_outcome("Mine", before="Old", suggested="New") == "edited_after_apply"


def _template(settings):
    from marketing_automations.storage.database import Database
    from marketing_automations.builder.template_io import ensure_seed
    from marketing_automations.storage.templates import TemplateRepository

    repo = TemplateRepository(Database(settings.db_path))
    ensure_seed(repo)
    rev = repo.published("minimal_product")
    return Manifest.model_validate(rev.manifest), TemplateSettings.model_validate(rev.settings)


def test_mismatch_report_names_removed_missing_and_too_long_fields(settings):
    manifest, tset = _template(settings)
    ok = {"headline": "Fresh roast", "offer": "20% off", "cta": "Shop now"}
    assert mismatch_report(manifest, tset, ok) == {"removed": [], "missing_required": [], "over_max": []}

    shown = {f.key: f for f in form_fields(manifest, tset)}
    report = mismatch_report(manifest, tset, {
        "headline": "x" * (shown["headline"].max_chars + 1), "cta": "", "old_field": "kept but not shown"})
    assert report["removed"] == ["old_field"]
    assert report["missing_required"] == [shown["cta"].label]
    assert report["over_max"] == [{"field": shown["headline"].label, "length": shown["headline"].max_chars + 1,
                                   "max": shown["headline"].max_chars}]
