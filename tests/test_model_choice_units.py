"""Unit tests for ADR 0012."""

import threading
import time

import pytest

from marketing_automations.ai.backend import AnthropicBackend, AIRequest
from marketing_automations.ai.config import AIConfig, FeatureModel
from marketing_automations.ai.openai_backend import OpenAIBackend
from marketing_automations.ai.priced import PricedAI
from marketing_automations.costs.calls import CallLog
from marketing_automations.costs.pricing import PriceList
from marketing_automations.design import samples
from marketing_automations.storage.database import Database
from tests.fakes import PRICES_TOML, ModelBackend

SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


class Stop(Exception):
    pass


class Client:
    """Records the options an adapter sets before it sends, then stops."""

    def __init__(self):
        self.options = None
        self.base_url = "https://x"
        stop = lambda **kw: (_ for _ in ()).throw(Stop())  # noqa: E731
        self.beta = type("B", (), {"messages": type("M", (), {"stream": staticmethod(stop)})})
        self.chat = type("C", (), {"completions": type("P", (), {"create": staticmethod(stop)})})

    def with_options(self, **kw):
        self.options = kw
        return self


@pytest.mark.parametrize("adapter", [AnthropicBackend, OpenAIBackend])
@pytest.mark.parametrize("limit, expected", [(600, {"timeout": 600, "max_retries": 0}), (None, None)])
def test_a_time_limited_request_is_not_resent(adapter, limit, expected):
    client = Client()
    req = AIRequest("m", None, None, "s", [], SCHEMA, 10, time_limit=limit)
    with pytest.raises(Stop):
        adapter(client).complete(req)
    assert client.options == expected


def test_a_call_can_override_the_model_of_its_feature(tmp_path):
    (tmp_path / "p.toml").write_text(PRICES_TOML)
    backend = ModelBackend({"claude-sonnet-5": {}})
    calls = CallLog(Database(tmp_path / "db.sqlite"))
    ai = PricedAI(calls, PriceList.load(tmp_path / "p.toml"), backend, AIConfig())
    data, problems, cost = ai.call("template_create", [], SCHEMA, lambda d: [], system="s", template_id="t",
                                   model=FeatureModel("claude-sonnet-5", "low", None), time_limit=600)
    assert (backend.requests[0].model, backend.requests[0].effort, backend.requests[0].time_limit) == (
        "claude-sonnet-5", "low", 600)
    assert calls.cost_of(ai.last_call_id) == cost > 0


def test_sample_image_is_complete_for_every_thread(tmp_path, monkeypatch):
    real = samples._cutout

    class Slow:
        def save(self, path, *a):
            open(path, "wb").write(b"half")
            time.sleep(0.2)
            real().save(path, *a)

    monkeypatch.setattr(samples, "_cutout", Slow)
    seen = []

    def read():
        path = samples.sample_product("cutout", tmp_path)
        seen.append(path.read_bytes()[:4])

    first = threading.Thread(target=read)
    first.start()
    time.sleep(0.05)
    read()
    first.join()
    assert seen == [b"\x89PNG", b"\x89PNG"]


def test_a_provider_adapter_is_built_once_for_parallel_calls(monkeypatch):
    from marketing_automations.ai import providers

    built = []

    def build(provider):
        time.sleep(0.05)
        built.append(provider.id)
        return ModelBackend()

    class Cat:
        def provider(self, pid):
            from marketing_automations.catalogue.repository import Provider
            return Provider(pid, pid, "openai", "https://x", "X_KEY", True, None)

    monkeypatch.setenv("X_KEY", "k")
    monkeypatch.setattr(providers, "build_backend", build)
    backends = providers.ProviderBackends(Cat())
    req = AIRequest("m", None, None, "s", [], SCHEMA, 10, provider_id="x")
    threads = [threading.Thread(target=backends.complete, args=(req,)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert built == ["x"]


# ---- storage

def _repos(tmp_path):
    from marketing_automations.storage.drafts import DraftRepository
    from marketing_automations.storage.templates import TemplateRepository
    db = Database(tmp_path / "db.sqlite")
    return DraftRepository(db), TemplateRepository(db)


DESIGN = {"design_name": "n", "html": "h", "css": "c", "settings": {}, "manifest": {}, "note": ""}


def _brief(repo, tid, *models):
    repo.create_request(template_id=tid, name=None, style="s")
    return _add_round(repo, tid, *models)


def _add_round(repo, tid, *models, **over):
    values = {"inputs": {}, "tags_used": [], "tags_removed": [], "free_text": "p", "request_text": "r", **over}
    rnd = repo.add_round(tid, **values)
    return repo.add_candidates(tid, rnd["id"], [{"model": m, "effort": "low"} for m in models])


def test_templates_keep_choices_and_copies_carry_them(tmp_path):
    _, templates = _repos(tmp_path)
    tpl, _ = templates.create(name="a", style="s", source="seed", html="h", css="c", settings={}, manifest={})
    assert tpl.ai_choices == {}
    templates.set_choice(tpl.id, "template_edit", {"model": "m", "effort": None})
    assert templates.get(tpl.id).ai_choices == {"template_edit": {"model": "m", "effort": None}}
    assert templates.get(tpl.id).updated_at == tpl.updated_at
    copy, _ = templates.duplicate(tpl.id)
    assert copy.ai_choices == templates.get(tpl.id).ai_choices


def test_a_finished_draft_is_not_overwritten(tmp_path):
    repo, _ = _repos(tmp_path)
    [cid] = _brief(repo, "t", "m")
    repo.fail_running("interrupted")
    repo.finish(cid, design=DESIGN, error=None, cost=0, duration_ms=1)
    assert (repo.candidate(cid)["status"], repo.candidate(cid)["html"]) == ("failed", None)


def test_first_save_clears_designs_and_drops_running_drafts(tmp_path):
    repo, _ = _repos(tmp_path)
    ok, running = _brief(repo, "t", "a", "b")
    repo.finish(ok, design=DESIGN, error=None, cost=5, duration_ms=1)
    repo.set_kept("t", ok)
    repo.mark_saved("t")
    repo.finish(running, design=DESIGN, error=None, cost=7, duration_ms=1)
    first = repo.request("t")["saved_at"]
    repo.mark_saved("t")
    assert repo.request("t")["saved_at"] == first
    got = [(c["status"], c["html"], c["cost_micro_usd"]) for c in repo.candidates("t")]
    assert got == [("ok", None, 5), ("dropped", None, 7)]


def test_summary_counts_saved_comparisons_only(tmp_path):
    from marketing_automations.costs.pricing import Cost
    repo, _ = _repos(tmp_path)

    def brief(tid, *drafts, keep=0, save=True):
        ids = _brief(repo, tid, *[m for m, *_ in drafts])
        for cid, (_, cost, ms) in zip(ids, drafts):
            repo.finish(cid, design=DESIGN if cost else None, error=None if cost else "x", cost=cost or 0,
                        duration_ms=ms)
        repo.set_kept(tid, ids[keep])
        if save:
            repo.mark_saved(tid)

    brief("1", ("a", 10, 100), ("b", 20, 200))
    brief("2", ("a", Cost(30, up_to=True), 300), ("b", 40, 400), keep=1)
    brief("3", ("a", 1000, 1), ("b", None, 1))  # one success: no comparison
    brief("4", ("a", 1000, 1), ("b", 1000, 1), save=False)
    got = {r["model_id"]: r for r in repo.results()}
    assert (got["a"]["compared"], got["a"]["kept"], got["a"]["failed"]) == (2, 1, 0)
    assert (got["a"]["cost"], got["a"]["up_to"], got["a"]["duration_ms"]) == (20, 1, 200)
    assert (got["b"]["compared"], got["b"]["kept"], got["b"]["failed"]) == (2, 1, 1)


def test_rounds_are_numbered_per_brief_and_outlive_the_save(tmp_path):
    repo, _ = _repos(tmp_path)
    [first] = _brief(repo, "t", "a")
    _brief(repo, "other", "a")
    _add_round(repo, "t", "a", inputs={"mood": "calm"}, tags_used=["x"], tags_removed=["y"], free_text="q")
    repo.finish(first, design=DESIGN, error=None, cost=0, duration_ms=1)
    repo.set_kept("t", first)
    repo.mark_saved("t")
    rounds = repo.rounds("t")
    assert [(r["number"], r["free_text"], r["request_text"]) for r in rounds] == [(1, "p", "r"), (2, "q", "r")]
    assert (rounds[1]["inputs"], rounds[1]["tags_used"], rounds[1]["tags_removed"]) == ({"mood": "calm"}, ["x"], ["y"])
    assert repo.candidate(first)["round_id"] == rounds[0]["id"]
    repo.set_request_text(rounds[0]["id"], "other")  # what was sent is never rewritten
    assert repo.round(rounds[0]["id"])["request_text"] == "r"


def test_summary_compares_the_kept_drafts_round_only(tmp_path):
    repo, _ = _repos(tmp_path)
    one = _brief(repo, "t", "a", "b")
    two = _add_round(repo, "t", "a", "c")
    [lone] = _add_round(repo, "t", "a")
    for cid in (*one, *two, lone):
        repo.finish(cid, design=DESIGN, error=None, cost=10, duration_ms=1)
    repo.set_kept("t", two[1])
    repo.mark_saved("t")
    assert {r["model_id"]: (r["compared"], r["kept"]) for r in repo.results()} == {"a": (1, 0), "c": (1, 1)}
