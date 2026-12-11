import io
import json

import pytest
from PIL import Image

from marketing_automations.ai.backend import AIError, AIRefused, AIResult, UsagePart
from marketing_automations.builder.models import Manifest
from marketing_automations.builder.service import BuilderError, BuilderService, RoundRejected, StressFailed
from marketing_automations.costs.calls import CallLog
from marketing_automations.costs.pricing import MissingPrice, PriceList, Usage
from marketing_automations.settings import Settings
from marketing_automations.storage.brand_io import ensure_brand_seeds
from marketing_automations.storage.brands import BrandRepository
from marketing_automations.storage.database import Database
from marketing_automations.storage.templates import TemplateRepository
from tests.conftest import REPO_ROOT
from tests.fakes import PRICES_TOML, FakeBackend, good_answer


@pytest.fixture
def env(tmp_path):
    settings = Settings(root=REPO_ROOT, data_dir=tmp_path / "data")
    db = Database(settings.db_path)
    p = tmp_path / "prices.toml"
    p.write_text(PRICES_TOML)
    repo, calls = TemplateRepository(db), CallLog(db)
    brands = BrandRepository(db)
    ensure_brand_seeds(brands, settings)  # Pinespin now lives in the database, not clients/

    def make(*answers, **kw):
        backend = FakeBackend(*answers, **kw)
        return BuilderService(settings, repo, calls, PriceList.load(p), backend, brands=brands), backend

    return settings, repo, calls, make, p


def reference_png():
    buf = io.BytesIO()
    Image.new("RGB", (2400, 1200), "orange").save(buf, "PNG")
    return buf.getvalue()


def test_create_from_prompt_logs_cost_and_builds_manifest(env):
    _, repo, calls, make, _ = env
    svc, backend = make(good_answer())
    out = svc.create(style="minimal_product", prompt="Clean wallet ad", name="My tpl")
    tpl = out.template
    assert tpl.status == "draft" and tpl.name == "My tpl" and out.revision.source == "ai_create"
    m = Manifest.model_validate(out.revision.manifest)
    assert m.field("headline").max_chars == 70 and m.field("offer").required is False
    assert m.field("logo") is None and m.field("product_image") is not None
    # 1000*4 + 500*20 = 14000 micro-$
    assert out.round_cost_micro_usd == 14000 == out.total_cost_micro_usd
    assert calls.for_template(tpl.id)[0]["feature"] == "template_create"
    assert backend.requests[0].model == "claude-opus-5-5"


def test_create_from_reference_stores_and_shrinks_image(env):
    settings, repo, _, make, _ = env
    svc, backend = make(good_answer())
    out = svc.create(style="offer_sale", reference=reference_png())
    img_blocks = [b for b in backend.requests[0].messages[-1]["content"] if b["type"] == "image"]
    assert len(img_blocks) == 1
    import base64
    sent = Image.open(io.BytesIO(base64.b64decode(img_blocks[0]["source"]["data"])))
    assert max(sent.size) <= 1024
    assert settings.media_path(out.template.reference_image_uri).is_file()


def test_create_validation(env):
    svc, _ = env[3]()
    with pytest.raises(BuilderError):
        svc.create(style="minimal_product")  # no prompt, no reference
    with pytest.raises(BuilderError):
        svc.create(style="nope", prompt="x")


def test_contract_violation_retries_once_and_both_calls_are_costed(env):
    _, repo, calls, make, _ = env
    bad = good_answer(html='<div class="canvas"><script>1</script></div>')
    svc, backend = make(bad, good_answer())
    out = svc.create(style="minimal_product", prompt="x")
    assert len(backend.requests) == 2
    retry_text = backend.requests[1].messages[-1]["content"][-1]["text"]
    assert "<script> is not allowed" in retry_text
    rows = calls.for_template(out.template.id)
    assert [r["status"] for r in rows] == ["invalid_output", "ok"]
    assert out.round_cost_micro_usd == 28000


def test_second_violation_rejects_round_and_keeps_previous_revision(env):
    _, repo, calls, make, _ = env
    svc, _ = make(good_answer())
    out = svc.create(style="minimal_product", prompt="x")
    bad = good_answer(css=good_answer()["css"] + ".a{color:#fff}")
    svc2, _ = make(bad, bad)
    svc2.templates = repo
    head_before = repo.head(out.template.id).id
    with pytest.raises(RoundRejected) as ei:
        svc2.edit(out.template.id, "make it pop")
    assert "Hex colours" in " ".join(ei.value.violations)
    assert repo.head(out.template.id).id == head_before
    assert [r["status"] for r in calls.for_template(out.template.id)] == ["ok", "invalid_output", "invalid_output"]


def test_missing_price_blocks_call_before_sending(env, tmp_path):
    settings, repo, calls, make, prices_path = env
    prices_path.write_text(PRICES_TOML.replace("claude-opus-5-5", "something-else"))
    svc, backend = make(good_answer())
    with pytest.raises(MissingPrice):
        svc.create(style="minimal_product", prompt="x")
    assert backend.requests == [] and calls.per_month() == []


def test_missing_fallback_price_also_blocks(env):
    _, _, _, make, prices_path = env
    prices_path.write_text(PRICES_TOML.replace("claude-opus-4-8", "other"))
    svc, backend = make(good_answer())
    with pytest.raises(MissingPrice):
        svc.create(style="minimal_product", prompt="x")
    assert backend.requests == []


def test_refusal_and_errors_are_logged(env):
    _, _, calls, make, _ = env
    refused = AIResult(None, [UsagePart("claude-opus-5-5", Usage(100, 5))], stop_reason="refusal", error="declined")
    svc, _ = make(refused)
    with pytest.raises(AIRefused):
        svc.create(style="minimal_product", prompt="x")
    row = calls.per_month()
    assert row[0]["calls"] == 1 and row[0]["cost_micro_usd"] == 500

    class Boom:
        def complete(self, req):
            raise AIError("down")
    svc.backend = Boom()
    with pytest.raises(AIError):
        svc.create(style="minimal_product", prompt="x")
    assert calls.per_month()[0]["calls"] == 2


def test_no_backend_configured(env):
    settings, repo, calls, make, p = env
    svc = BuilderService(settings, repo, calls, PriceList.load(p), None)
    with pytest.raises(BuilderError, match="ANTHROPIC_API_KEY"):
        svc.create(style="minimal_product", prompt="x")


def test_fallback_parts_priced_at_serving_model(env):
    _, _, calls, make, prices_path = env
    prices_path.write_text(PRICES_TOML.replace(
        '[models."claude-opus-4-8"]\neffective_from = "2026-01-01"\ninput = 4.0', '[models."claude-opus-4-8"]\neffective_from = "2026-01-01"\ninput = 10.0', 1))
    answer = AIResult(good_answer(), [UsagePart("claude-opus-5-5", Usage(1000, 0)), UsagePart("claude-opus-4-8", Usage(1000, 0))])
    svc, _ = make(answer)
    out = svc.create(style="minimal_product", prompt="x")
    assert out.round_cost_micro_usd == 1000 * 4 + 1000 * 10


def test_edit_merges_settings_patch_and_keeps_manual_max_chars(env):
    _, repo, calls, make, _ = env
    svc, _ = make(good_answer())
    tid = svc.create(style="minimal_product", prompt="x").template.id
    svc.apply_controls(tid, max_chars={"headline": 33})
    edit = good_answer(settings_patch=json.dumps({"slots": {"headline": {"max_size": 90}}}),
                       fields=[{"key": "headline", "max_chars": 80}])
    svc2, backend2 = make(edit, model="claude-sonnet-5-5")
    out = svc2.edit(tid, "make the headline smaller", history=[{"role": "user", "content": "hi"}])
    s = out.revision.settings
    assert s["slots"]["headline"]["max_size"] == 90 and s["slots"]["headline"]["weight"] == 700  # merged, not replaced
    assert Manifest.model_validate(out.revision.manifest).field("headline").max_chars == 33  # user's value wins
    assert backend2.requests[0].model == "claude-sonnet-5-5"
    assert out.revision.source == "ai_edit" and out.total_cost_micro_usd > out.round_cost_micro_usd


def test_invalid_settings_patch_triggers_retry(env):
    _, _, calls, make, _ = env
    svc, backend = make(good_answer(settings_patch=json.dumps({"default_fonts": {"heading": "comic-sans"}})), good_answer())
    svc.create(style="minimal_product", prompt="x")
    assert "comic-sans" in backend.requests[1].messages[-1]["content"][-1]["text"]


def test_controls_create_revision_without_ai(env):
    _, repo, calls, make, _ = env
    svc, backend = make(good_answer())
    tid = svc.create(style="minimal_product", prompt="x").template.id
    head = repo.head(tid)
    s = dict(head.settings)
    s["logo"] = {**s["logo"], "corner": "bottom_right"}
    rev = svc.apply_controls(tid, settings=s, max_chars={"cta": 9999})
    assert rev.source == "controls" and rev.settings["logo"]["corner"] == "bottom_right"
    assert Manifest.model_validate(rev.manifest).field("cta").max_chars == 24  # clamped to catalog limit
    assert len(backend.requests) == 1  # no AI call for controls
    with pytest.raises(BuilderError):
        svc.apply_controls(tid, settings={"slots": {"nope": {}}})
    assert repo.undo(tid).id == head.id


def test_save_blocked_by_stress_failure_then_allowed(env):
    _, repo, _, make, _ = env
    svc, _ = make(good_answer())
    tid = svc.create(style="minimal_product", prompt="x").template.id
    bad = json.loads(json.dumps(repo.head(tid).settings))
    bad["slots"]["headline"].update(min_size=300, max_size=300)
    svc.apply_controls(tid, settings=bad)
    with pytest.raises(StressFailed) as ei:
        svc.save(tid, "Named")
    assert not ei.value.result.passed
    t = repo.get(tid)
    assert t.status == "draft" and t.published_revision_id is None
    repo.undo(tid)
    tpl, result = svc.save(tid, "Named")
    assert result.passed and tpl.status == "active" and tpl.name == "Named"
    assert tpl.published_revision_id == tpl.head_revision_id


def test_suggest_sends_render_and_returns_list(env):
    _, _, calls, make, _ = env
    svc, _ = make(good_answer())
    tid = svc.create(style="minimal_product", prompt="x").template.id
    svc2, backend = make({"suggestions": [{"title": "T", "why": "W", "change_request": "C"}]})
    items, cost = svc2.suggest(tid)
    assert items[0]["change_request"] == "C" and cost == 14000
    assert any(b["type"] == "image" for b in backend.requests[0].messages[0]["content"])
    assert calls.for_template(tid)[-1]["feature"] == "template_suggest"
    svc3, b3 = make(good_answer(notes="Applied"))
    out = svc3.accept_suggestion(tid, "C")
    assert out.revision.source == "ai_suggest" and b3.requests[0].model == "claude-sonnet-5-5"


def test_preview_is_self_contained_and_supports_brand(env):
    _, _, _, make, _ = env
    svc, _ = make(good_answer())
    tid = svc.create(style="minimal_product", prompt="x").template.id
    doc = svc.preview_html(tid, palette="dark")
    assert "file://" not in doc and "data:image/png" in doc
    assert "logo.svg" not in doc and 'data-slot="logo"' not in doc
    branded = svc.preview_html(tid, brand_id="pinespin")
    assert 'data-slot="logo"' in branded and "#F4EBDD" in branded
    with pytest.raises(BuilderError):
        svc.preview_html(tid, palette="neon")
