"""Opt-in smoke test against the real Anthropic API. Costs money; never runs by default.

Run with:  uv run pytest -m live -s

Everything is written to pytest's temp dir, so the real data/runs.db (and the templates shown in
the builder page) are never touched.
"""

import pytest
from dotenv import load_dotenv

from marketing_automations.ai.backend import AnthropicBackend
from marketing_automations.builder.models import Manifest
from marketing_automations.builder.service import BuilderService
from marketing_automations.costs.calls import CallLog
from marketing_automations.costs.pricing import PriceList
from marketing_automations.settings import Settings
from marketing_automations.storage.database import Database
from marketing_automations.storage.templates import TemplateRepository
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.live


def test_create_template_with_the_real_ai(tmp_path):
    load_dotenv(REPO_ROOT / ".env")
    try:
        backend = AnthropicBackend()
    except Exception as exc:
        pytest.skip(f"No usable Anthropic client: {exc}")
    if not backend.client.api_key and not backend.client.auth_token:
        pytest.skip("No ANTHROPIC_API_KEY found in the environment or .env")

    settings = Settings(root=REPO_ROOT, data_dir=tmp_path / "data")  # throwaway database and media
    assert settings.db_path.is_relative_to(tmp_path)
    db = Database(settings.db_path)
    repo, calls = TemplateRepository(db), CallLog(db)
    svc = BuilderService(settings, repo, calls, PriceList.load(settings.prices_path), backend)

    out = svc.create(style="minimal_product", prompt="A clean, minimal ad for a leather wallet.")

    manifest = Manifest.model_validate(out.revision.manifest)
    assert out.revision.source == "ai_create" and manifest.fields
    assert out.round_cost_micro_usd > 0 and out.total_cost_micro_usd == out.round_cost_micro_usd
    rows = calls.for_template(out.template.id)
    assert rows and all(r["status"] == "ok" for r in rows)
    print(f"\nLIVE SMOKE: cost=${out.round_cost_micro_usd / 1_000_000:.4f} "
          f"calls={len(rows)} models={[r['requested_model'] for r in rows]}")
