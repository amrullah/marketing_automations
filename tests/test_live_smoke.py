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


def test_suggest_a_font_with_the_real_ai(tmp_path):
    """One real "Suggest a font" call (Sonnet, low effort): about 1-2 cents (ADR 0003 #12)."""
    import io

    from PIL import Image, ImageDraw, ImageFont

    from marketing_automations.brand.service import BrandService
    from marketing_automations.builder import fonts
    from marketing_automations.storage.brands import BrandRepository

    load_dotenv(REPO_ROOT / ".env")
    try:
        backend = AnthropicBackend()
    except Exception as exc:
        pytest.skip(f"No usable Anthropic client: {exc}")
    if not backend.client.api_key and not backend.client.auth_token:
        pytest.skip("No ANTHROPIC_API_KEY found in the environment or .env")

    settings = Settings(root=REPO_ROOT, data_dir=tmp_path / "data")
    db = Database(settings.db_path)
    calls = CallLog(db)
    svc = BrandService(settings, BrandRepository(db), TemplateRepository(db), calls,
                       PriceList.load(settings.prices_path), backend)

    # A clear serif headline and sans body text, drawn with curated fonts so the right answer is known.
    im = Image.new("RGB", (1200, 700), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.text((60, 80), "Autumn Collection", fill="#111111",
           font=ImageFont.truetype(str(fonts.get("playfair-display").file(700)), 96))
    d.text((60, 260), "Handmade leather goods, built to last a lifetime.", fill="#333333",
           font=ImageFont.truetype(str(fonts.get("inter").file(400)), 40))
    buf = io.BytesIO()
    im.save(buf, "PNG")

    brand, ref = svc.create("Live Smoke Brand", buf.getvalue())
    out, cost = svc.suggest_fonts(brand.id, ref["uri"])

    catalogue = fonts.catalog()
    assert out["heading"] and out["body"]
    assert all(s["font_id"] in catalogue for role in ("heading", "body") for s in out[role])
    rows = calls.for_brand(brand.id)
    assert cost > 0 and rows and rows[-1]["status"] == "ok"
    print(f"\nLIVE FONT SUGGEST: cost=${cost / 1_000_000:.4f} heading={[s['font_id'] for s in out['heading']]} "
          f"body={[s['font_id'] for s in out['body']]}")


def test_review_a_creative_with_the_real_ai(tmp_path):
    """One real critique of a draft: five rubric items, valid suggestions, a logged cost. Costs about $0.10-0.15."""
    from fastapi.testclient import TestClient

    from marketing_automations.api.app import create_app

    load_dotenv(REPO_ROOT / ".env")
    try:
        backend = AnthropicBackend()
    except Exception as exc:
        pytest.skip(f"No usable Anthropic client: {exc}")
    if not backend.client.api_key and not backend.client.auth_token:
        pytest.skip("No ANTHROPIC_API_KEY found in the environment or .env")

    settings = Settings(root=REPO_ROOT, data_dir=tmp_path / "data")
    client = TestClient(create_app(settings, backend=backend))
    values = {"headline": "Our wallet is the best wallet you will ever buy, guaranteed", "offer": "50% off today only!!!", "cta": "Buy now"}
    draft = client.post("/api/creatives", json={"brand": "pinespin", "template_id": "minimal_product", "values": values}).json()
    r = client.post(f"/api/creatives/{draft['id']}/review")
    assert r.status_code == 200, r.text
    body = r.json()
    assert [i["key"] for i in body["items"]] == ["hook", "cta", "visual_style", "text_amount", "pushiness"]
    assert body["cost_micro_usd"] > 0
    print(f"\nreview cost: ${body['cost_micro_usd'] / 1e6:.4f}")
