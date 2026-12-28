"""One priced, logged AI call (ADR 0002 #10), shared by the template builder and brand kits.

No approved price for the model (or its fallback), no call. Every call is logged with the prices it was charged at,
including failed, refused and invalid ones, because they still cost money. That holds even when the provider reports a
model name we do not know: the call is logged as an estimate first, and only then fails (ADR 0011 #8).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..costs.calls import CallLog, CallPart
from ..catalogue.names import is_dated_version
from ..costs.pricing import Cost, PriceSource
from .backend import AIBackend, AIError, AINotConfigured, AIRefused, AIRequest, UsagePart
from .config import AIConfig, FeatureModel
from .structure import NOT_JSON, structure_problems

log = logging.getLogger(__name__)

NOT_CONFIGURED = ("The AI is not set up. Put ANTHROPIC_API_KEY=... in the .env file in the project folder and "
                  "restart the app.")


class UnknownModel(AIError):
    def __init__(self, reported: str, requested: str) -> None:
        super().__init__(
            f"The AI answered as “{reported}”, which is not a known name for “{requested}”. The answer was not used, and "
            f"its cost is logged as an estimate. To accept this name, add it to the accepted names of “{requested}” on "
            "the Models and prices screen (in Settings).")


def _has_image(messages: list[dict]) -> bool:
    return any(b["type"] == "image" for m in messages if isinstance(m["content"], list) for b in m["content"])


@dataclass
class PricedAI:
    calls: CallLog
    prices: PriceSource
    backend: AIBackend | None
    config: AIConfig
    last_call_id: int | None = field(default=None, init=False)  # the ai_calls row of the latest call

    def configured(self, feature: str) -> bool:
        """Whether the feature's provider has a key."""
        check = getattr(self.backend, "configured", None)  # only the app's own backend knows several providers
        return self.backend is not None and (check is None or check(self.config.for_feature(feature).provider_id))

    def _part(self, part: UsagePart, fm: FeatureModel) -> CallPart | None:
        """The part with its price, or None when the reported name is unknown."""
        if self.prices.has(part.model):
            return CallPart(self.prices.require(part.model), part.usage)
        for asked in filter(None, (fm.model, fm.fallback)):
            if is_dated_version(part.model, asked) or (asked == fm.model and part.model in fm.accepted_names):
                return CallPart(replace(self.prices.require(asked), model=part.model), part.usage)
        return None

    def call(
        self, feature: str, messages: list[dict], schema: dict, validate: Callable[[dict], list[str]], *,
        system: str, template_id: str | None = None, revision_id: str | None = None, brand_id: str | None = None,
        creative_id: str | None = None, creative_revision_id: str | None = None, model: FeatureModel | None = None,
        time_limit: float | None = None,
    ) -> tuple[dict, list[str], Cost]:
        """Returns (data, problems, cost_micro_usd). Raises AIRefused/AIError when there is no usable answer."""
        fm = model or self.config.for_feature(feature)
        self.prices.require(fm.model)  # raises MissingPrice
        if fm.fallback:
            self.prices.require(fm.fallback)
        if self.backend is None:
            raise AINotConfigured(NOT_CONFIGURED)
        if not fm.image_input and _has_image(messages):
            raise AINotConfigured(f"The model “{fm.model}” cannot read images. Choose another model for this on the "
                                  "Settings page, or work without an image.")
        if creative_id is not None:
            subject = f"creative={creative_id} revision={creative_revision_id}"
        else:
            subject = f"template={template_id} revision={revision_id}" if brand_id is None else f"brand={brand_id}"
        owner = dict(template_id=template_id, revision_id=revision_id, brand_id=brand_id,
                     creative_id=creative_id, creative_revision_id=creative_revision_id)
        req = AIRequest(fm.model, fm.fallback, fm.effort, system, messages, schema,
                        min(self.config.max_tokens, fm.max_output_tokens or self.config.max_tokens),
                        provider_id=fm.provider_id, strict_output=fm.strict_output, time_limit=time_limit)
        try:
            result = self.backend.complete(req)
        except AIError as exc:
            log.error("AI call failed: feature=%s %s model=%s: %s", feature, subject, fm.model, exc)
            self.last_call_id = self.calls.record(feature=feature, requested_model=fm.model, parts=[],
                                                  status="error", **owner).id
            raise
        priced = [(p, self._part(p, fm)) for p in result.parts]
        unknown = next((p.model for p, known in priced if known is None), None)
        estimate = self.prices.require(fm.model)
        parts = [known or CallPart(replace(estimate, model=p.model), p.usage) for p, known in priced]
        problems: list[str] = []
        data = result.data
        if unknown is not None:
            status = "unknown_model"
        elif data is None and result.not_json and not fm.strict_output:
            data, problems, status = {}, [NOT_JSON], "invalid_output"  # retried like any other wrong answer
        elif data is None:
            status = "refused" if result.stop_reason == "refusal" else "error"
        else:
            problems = [] if fm.strict_output else structure_problems(data, schema)
            problems = problems or validate(data)
            status = "invalid_output" if problems else "ok"
        logged = self.calls.record(feature=feature, requested_model=fm.model, parts=parts, status=status,
                                   request_id=result.request_id, estimated=unknown is not None, **owner)
        self.last_call_id = logged.id
        log.info("AI call logged: feature=%s %s model=%s status=%s cost_micro_usd=%s request_id=%s",
                 feature, subject, fm.model, status, logged.cost_micro_usd, result.request_id)
        if problems:
            log.warning("AI output was not usable (%s): %s", subject, "; ".join(problems[:5]))
        if unknown is not None:
            raise UnknownModel(unknown, fm.model)
        if data is None:
            exc_type = AIRefused if status == "refused" else AIError
            raise exc_type(result.error or "The AI did not return a usable answer.")
        return data, problems, logged.cost_micro_usd
