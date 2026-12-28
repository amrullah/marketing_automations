"""A scripted AI backend: replays recorded answers, never calls the network."""

import json
import threading
import time

from PIL import Image, ImageChops

from marketing_automations.ai.backend import AIRequest, AIResult, UsagePart
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.costs.pricing import Usage

PRICES_TOML = "\n".join(
    f'[models."{m}"]\neffective_from = "2026-01-01"\ninput = 4.0\noutput = 20.0\n'
    "cache_write_5m = 5.0\ncache_write_1h = 8.0\ncache_read = 0.2\n"
    for m in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-4-8", "claude-sonnet-5")
)


def good_answer(**over) -> dict:
    seed = load_seed_parts()
    data = {
        "name": "AI Template", "html": seed["html"], "css": seed["css"],
        "settings_patch": json.dumps(seed["settings"]),
        "fields": [{"key": "headline", "max_chars": 70}, {"key": "cta", "max_chars": 20}],
        "product_image_mode": "cutout", "notes": "Built a minimal layout.",
    }
    data.update(over)
    return data


class FakeBackend:
    def __init__(self, *answers, usage=Usage(1000, 500), model="claude-opus-5-5"):
        self.answers, self.requests, self.usage, self.model = list(answers), [], usage, model

    def complete(self, request: AIRequest) -> AIResult:
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, AIResult):
            return answer
        return AIResult(answer, [UsagePart(self.model, self.usage)], request_id="req_fake", stop_reason="end_turn")


def review_answer(**suggestions) -> dict:
    """A valid five-item rubric answer. `suggestions` maps item key -> list of (field, suggested)."""
    keys = ("hook", "cta", "visual_style", "text_amount", "pushiness")
    return {"items": [
        {
            "key": k,
            "verdict": "needs_work" if suggestions.get(k) else "fine",
            "why": f"{k} verdict.",
            "suggestions": [{"field": f, "suggested": s} for f, s in suggestions.get(k, [])],
        }
        for k in keys
    ]}


class FakeRemover:
    """A background remover without a model: near-white pixels become transparent."""

    def __init__(self, key="main", label="Main (backend)", note=None, error=None, unavailable=None):
        self.key, self.label, self.note = key, label, note
        self.error, self.unavailable = error, unavailable
        self.calls: list[tuple[int, int]] = []
        self.hold = threading.Event()  # clear() it to keep a removal "working"
        self.hold.set()

    def unavailable_reason(self) -> str | None:
        return self.unavailable

    def remove(self, image: Image.Image) -> Image.Image:
        self.calls.append(image.size)
        self.hold.wait(10)
        if self.error:
            raise self.error
        r, g, b = image.convert("RGB").split()
        darkest = ImageChops.darker(ImageChops.darker(r, g), b)
        out = image.convert("RGBA")
        out.putalpha(darkest.point(lambda v: 0 if v > 240 else 255))
        return out


def litellm_entry(provider="anthropic", input=4.0, output=20.0, read=0.2, write=5.0, write_1h=8.0, mode="chat", **over):
    """One entry in LiteLLM's format (USD per token)."""
    entry = {
        "litellm_provider": provider, "mode": mode, "input_cost_per_token": input / 1e6,
        "output_cost_per_token": output / 1e6, "cache_read_input_token_cost": read / 1e6, "max_output_tokens": 128000,
        "supports_vision": True, "supports_response_schema": True, "source": f"https://{provider}.example/pricing",
    }
    if write is not None:
        entry["cache_creation_input_token_cost"] = write / 1e6
    if write_1h is not None:
        entry["cache_creation_input_token_cost_above_1hr"] = write_1h / 1e6
    entry.update(over)
    return entry


def modelsdev_entry(name, input=4.0, output=20.0, read=0.2, write=5.0, out=("text",), efforts=("low", "medium", "high")):
    """One model in models.dev's format (USD per million tokens)."""
    cost = {"input": input, "output": output, "cache_read": read}
    if write is not None:
        cost["cache_write"] = write
    return {"id": name, "name": name.replace("-", " ").title(), "cost": cost, "limit": {"output": 128000},
            "modalities": {"input": ["text", "image"], "output": list(out)}, "structured_output": True,
            "reasoning_options": [{"type": "effort", "values": list(efforts)}]}


class FakePriceLists:
    """Both public price lists, without the network. Starts with today's four Claude models at their seed prices."""

    CLAUDE = {"claude-opus-5-5": (4, 20, 0.2, 5, 8), "claude-sonnet-5-5": (2, 10, 0.1, 2.5, 4),
              "claude-opus-4-8": (5, 25, 0.5, 6.25, 10), "claude-sonnet-5": (2, 10, 0.2, 2.5, 4)}

    def __init__(self):
        self.litellm_down = self.modelsdev_down = False
        self.litellm_data, self.modelsdev_data = {}, {}
        for name, (i, o, r, w5, w1) in self.CLAUDE.items():
            self.add(name, input=i, output=o, read=r, write=w5, write_1h=w1)

    def add(self, name, provider="anthropic", *, second=None, only_first=False, **price):
        """List a model in both lists. `second` overrides values in models.dev, to make the lists disagree."""
        self.litellm_data[name] = litellm_entry(provider, **price)
        if not only_first:
            shared = {k: v for k, v in price.items() if k in ("input", "output", "read", "write")}
            models = self.modelsdev_data.setdefault(provider, {"models": {}})["models"]
            models[name] = modelsdev_entry(name, **{**shared, **(second or {})})

    def litellm(self) -> dict:
        from marketing_automations.catalogue.price_lists import ListUnavailable
        if self.litellm_down:
            raise ListUnavailable("LiteLLM")
        return self.litellm_data

    def modelsdev(self) -> dict:
        from marketing_automations.catalogue.price_lists import ListUnavailable
        if self.modelsdev_down:
            raise ListUnavailable("models.dev")
        return self.modelsdev_data


class ModelBackend:
    """A fake that answers by model, because parallel drafts have no fixed order (ADR 0012).

    `answers` maps a model to one answer, or to a list used in order (the last one repeats). An answer that is an
    exception is raised. Put a cleared Event in `hold[model]` to keep that model's call "working".
    """

    def __init__(self, answers: dict | None = None, usage=Usage(1000, 500)):
        self.answers, self.usage, self.requests = dict(answers or {}), usage, []
        self.hold: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def complete(self, request: AIRequest) -> AIResult:
        with self._lock:
            self.requests.append(request)
        if (event := self.hold.get(request.model)) is not None:
            event.wait(20)
        with self._lock:
            answer = self.answers.get(request.model, good_answer())
            if isinstance(answer, list):
                answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, AIResult):
            return answer
        return AIResult(answer, [UsagePart(request.model, self.usage)], request_id="req_fake", stop_reason="end_turn")


DRAFTS = "/api/builder/templates/drafts"


def start_drafts(c, *choices, **body) -> dict:
    """Start a brief with (model, effort) choices and return the 202 answer."""
    body = {"style": "minimal_product", "prompt": "wallet ad", **body}
    if choices:
        body["choices"] = [{"model": m, "effort": e} for m, e in choices]
    r = c.post(DRAFTS, json=body)
    assert r.status_code == 202, r.text
    return r.json()


def wait_drafts(c, tid: str, timeout: float = 20) -> dict:
    """The brief once no draft is running."""
    end = time.monotonic() + timeout
    while True:
        r = c.get(f"{DRAFTS}/{tid}")
        assert r.status_code == 200, r.text
        brief = r.json()
        if all(d["status"] != "running" for d in brief["drafts"]):
            return brief
        assert time.monotonic() < end, "drafts did not finish"
        time.sleep(0.02)


def keep_single(c, brief: dict) -> dict:
    """The brief, with its draft kept when there is only one and it succeeded: nothing is kept by itself (ADR 0013 #7)."""
    if [d["status"] for d in brief["drafts"]] != ["ok"]:
        return brief
    tid = brief["template_id"]
    r = c.post(f"{DRAFTS}/{tid}/candidates/{brief['drafts'][0]['id']}/keep")
    assert r.status_code == 200, r.text
    return c.get(f"{DRAFTS}/{tid}").json()


def draft(c, *choices, **body) -> dict:
    """A finished brief. A single draft is kept, so its template exists."""
    return keep_single(c, wait_drafts(c, start_drafts(c, *choices, **body)["template_id"]))


class Answer:
    def __init__(self, status_code: int, body: dict):
        self.status_code, self.body, self.text = status_code, body, json.dumps(body)

    def json(self) -> dict:
        return self.body


def post_template(c, **data):
    """One first draft, waited for, kept, and answered as `POST /templates` did before drafts became jobs (ADR 0012 #2).

    201 with the new template; 422 with the draft's error; or the refusal to start it, as it came.
    """
    r = c.post(DRAFTS, json={"style": "minimal_product", **data})
    if r.status_code != 202:
        return r
    brief = keep_single(c, wait_drafts(c, r.json()["template_id"]))
    d = brief["drafts"][0]
    if d["status"] != "ok":
        return Answer(422, {"detail": d["error"]})
    state = c.get(f"/api/builder/templates/{brief['template_id']}").json()
    costs = {f"{name}{key[4:]}": src[key] for name, src in (("round_cost", d), ("total_cost", state["template"]))
             for key in ("cost_micro_usd", "cost_up_to", "cost_estimated")}
    return Answer(201, {"template": state["template"], "revision": state["head"], "notes": d["note"], **costs})
