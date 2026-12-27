"""Opt-in live test of the OpenAI-format connection. Costs money (well under 1 cent per provider); never runs by default.

Run with:  uv run pytest -m live tests/test_live_providers.py -s
Each test needs that provider's key and the owner's permission. Everything is written to a temp dir.
"""

import os

import pytest
from dotenv import load_dotenv

from marketing_automations.ai.config import FeatureModel
from marketing_automations.ai.priced import PricedAI
from marketing_automations.ai.providers import ProviderBackends
from marketing_automations.catalogue.price_lists import PublicPriceLists
from marketing_automations.catalogue.service import Catalogue
from marketing_automations.costs.calls import CallLog
from marketing_automations.settings import Settings
from marketing_automations.storage.database import Database
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.live

SCHEMA = {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"], "additionalProperties": False}


@pytest.mark.parametrize("provider, name, key", [
    ("deepseek", "deepseek-flash", "DEEPSEEK_API_KEY"), ("openai", "gpt-5.4-nano", "OPENAI_API_KEY")])
def test_a_small_call_returns_a_valid_answer_and_cost(tmp_path, provider, name, key):
    load_dotenv(REPO_ROOT / ".env")
    if not os.environ.get(key):
        pytest.skip(f"{key} is not set")
    db = Database(Settings(root=REPO_ROOT, data_dir=tmp_path / "data").db_path)
    catalogue, calls = Catalogue(db, PublicPriceLists()), CallLog(db)
    catalogue.seed(REPO_ROOT / "prices.toml")
    found = catalogue.lookup(provider, name)
    catalogue.add_model(found["model"], found["price"])
    m = catalogue.model(name)
    fm = FeatureModel(name, "low", None, provider_id=provider, strict_output=m.strict_output)

    class Config:
        max_tokens = 2000
        for_feature = staticmethod(lambda feature: fm)

    ai = PricedAI(calls, catalogue, ProviderBackends(catalogue), Config())
    messages = [{"role": "user", "content": [{"type": "text", "text": "Answer with the word: hello"}]}]
    data, problems, cost = ai.call("template_edit", messages, SCHEMA, lambda d: [], system="Be brief.", template_id="live")
    with db.connect() as conn:
        row = dict(conn.execute("SELECT * FROM ai_calls").fetchone())
    print(f"\nLIVE {provider}: served_by={row['serving_models']} cost=${cost / 1e6:.6f}")
    assert problems == [] and "hello" in data["word"].lower()
    p = found["price"]["prices"]
    expected = (row["input_tokens"] * p["input"] + row["output_tokens"] * p["output"]
                + row["cache_read_tokens"] * p["cache_read"] + row["cache_write_5m_tokens"] * p["cache_write_5m"])
    assert cost == round(expected) > 0 and row["status"] == "ok"
