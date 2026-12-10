import pytest

from marketing_automations.costs.calls import CallLog, CallPart
from marketing_automations.costs.pricing import (
    MissingPrice, ModelPrice, PriceList, Usage, cost_micro_usd,
)
from marketing_automations.settings import InvalidMediaUri, Settings
from marketing_automations.storage.database import Database

TOML = """
[models."m-a"]
effective_from = "2026-01-01"
input = 5.0
output = 25.0
cache_write_5m = 6.25
cache_write_1h = 10.0
cache_read = 0.5
"""


@pytest.fixture
def price(tmp_path):
    f = tmp_path / "prices.toml"
    f.write_text(TOML)
    return PriceList.load(f).require("m-a")


def test_cost_hand_calculated(price):
    # 1000*5 + 200*25 + 500*6.25 + 100*10 + 4000*0.5 = 5000+5000+3125+1000+2000 = 16125 micro-$
    usage = Usage(1000, 200, 500, 100, 4000)
    assert cost_micro_usd(price, usage) == 16125


def test_missing_model_refused(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text(TOML)
    with pytest.raises(MissingPrice):
        PriceList.load(f).require("unknown")


def test_call_log_keeps_price_snapshot_and_totals(tmp_path, price):
    db = Database(tmp_path / "x.db")
    log = CallLog(db)
    log.record(feature="template_create", requested_model="m-a", template_id="t1",
               parts=[CallPart(price, Usage(1000, 200))], status="ok")
    log.record(feature="template_edit", requested_model="m-a", template_id="t1",
               parts=[CallPart(price, Usage(0, 100))], status="invalid_output")
    assert log.total_for_template("t1") == 10000 + 2500
    assert log.per_template()[0]["calls"] == 2
    assert log.per_month()[0]["cost_micro_usd"] == 12500
    # a later price change must not alter stored figures
    other = ModelPrice("m-a", "2027-01-01", 50, 250, 0, 0, 0)
    assert cost_micro_usd(other, Usage(1000, 200)) != 10000
    assert log.total_for_template("t1") == 12500


def test_unknown_feature_rejected(tmp_path, price):
    with pytest.raises(ValueError):
        CallLog(Database(tmp_path / "x.db")).record(
            feature="nope", requested_model="m-a", parts=[], status="ok")


@pytest.mark.parametrize("bad", ["/etc/passwd", "../x.png", "a/../../x", "file:///x", "C:/x", ""])
def test_media_uri_rejects_escapes(tmp_path, bad):
    s = Settings(root=tmp_path, data_dir=tmp_path / "data")
    with pytest.raises(InvalidMediaUri):
        s.media_path(bad)


def test_media_uri_resolves(tmp_path):
    s = Settings(root=tmp_path, data_dir=tmp_path / "data")
    assert s.media_path("templates/a/ref.png") == tmp_path / "data/templates/a/ref.png"
    assert s.media_url("templates/a/ref.png") == "/media/templates/a/ref.png"
    assert s.media_file_url("a.png").startswith("file://")


def test_usage_iterations_without_model_fall_back_to_requested_or_fallback_model():
    from types import SimpleNamespace as NS

    from marketing_automations.ai.backend import _parts_from_usage

    def it(type_, model):
        return NS(type=type_, model=model, input_tokens=10, output_tokens=5, cache_creation=None,
                  cache_creation_input_tokens=0, cache_read_input_tokens=0)

    usage = NS(iterations=[it("message", None), it("fallback_message", None), it("message", "explicit-model")])
    parts = _parts_from_usage(usage, "requested", "fallback")
    assert [p.model for p in parts] == ["requested", "fallback", "explicit-model"]
