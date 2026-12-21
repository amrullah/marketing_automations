"""A scripted AI backend: replays recorded answers, never calls the network."""

import json
import threading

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
