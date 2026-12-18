"""Unit tests: AI call attribution to a draft (ADR 0005 #8) and the settings store (ADR 0005 #3)."""

import pytest

from marketing_automations.ai.config import AIConfig
from marketing_automations.costs.calls import CallLog, CallPart
from marketing_automations.costs.pricing import PriceList, Usage
from marketing_automations.storage.app_settings import AppSettingsRepository
from marketing_automations.storage.database import Database
from tests.fakes import PRICES_TOML


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "db" / "app.db")


def _part(tmp_path):
    f = tmp_path / "prices.toml"
    f.write_text(PRICES_TOML)
    return CallPart(PriceList.load(f).require("claude-opus-5-5"), Usage(1000, 500))


def test_a_review_call_is_logged_against_its_draft(db, tmp_path):
    log = CallLog(db)
    a = log.record(feature="creative_critique", requested_model="claude-opus-5-5", parts=[_part(tmp_path)],
                   status="ok", creative_id="c1", creative_revision_id="r1")
    log.record(feature="creative_critique", requested_model="claude-opus-5-5", parts=[_part(tmp_path)],
               status="ok", creative_id="c1", creative_revision_id="r2")
    log.record(feature="creative_critique", requested_model="claude-opus-5-5", parts=[_part(tmp_path)],
               status="ok", creative_id="c2")
    assert a.cost_micro_usd > 0
    assert log.total_for_creative("c1") == 2 * a.cost_micro_usd
    assert log.total_for_creative("nobody") == 0


def test_critique_runs_on_opus_at_medium_effort():
    fm = AIConfig().for_feature("creative_critique")
    assert fm.model.startswith("claude-opus") and fm.effort == "medium"


def test_settings_store_round_trips_and_overwrites(db):
    store = AppSettingsRepository(db)
    assert store.get("instant_checks") is None
    store.set("instant_checks", {"hook_max_words": 5})
    store.set("instant_checks", {"hook_max_words": 6})
    assert store.get("instant_checks") == {"hook_max_words": 6}
