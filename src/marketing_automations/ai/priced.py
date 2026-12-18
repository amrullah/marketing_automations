"""One priced, logged AI call (ADR 0002 #10), shared by the template builder and brand kits.

No price entry for the model (or its fallback), no call. Every call is logged with the prices it was charged at,
including failed, refused and invalid ones, because they still cost money.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from ..costs.calls import CallLog, CallPart
from ..costs.pricing import PriceList
from .backend import AIBackend, AIError, AIRefused, AIRequest
from .config import AIConfig

log = logging.getLogger(__name__)

NOT_CONFIGURED = ("The AI is not set up. Put ANTHROPIC_API_KEY=... in the .env file in the project folder and "
                  "restart the app.")


class AINotConfigured(Exception):
    pass


@dataclass
class PricedAI:
    calls: CallLog
    prices: PriceList
    backend: AIBackend | None
    config: AIConfig
    last_call_id: int | None = field(default=None, init=False)  # the ai_calls row of the latest call

    def call(
        self, feature: str, messages: list[dict], schema: dict, validate: Callable[[dict], list[str]], *,
        system: str, template_id: str | None = None, revision_id: str | None = None, brand_id: str | None = None,
        creative_id: str | None = None, creative_revision_id: str | None = None,
    ) -> tuple[dict, list[str], int]:
        """Returns (data, problems, cost_micro_usd). Raises AIRefused/AIError when there is no usable answer."""
        fm = self.config.for_feature(feature)
        self.prices.require(fm.model)  # raises MissingPrice
        self.prices.require(fm.fallback)
        if self.backend is None:
            raise AINotConfigured(NOT_CONFIGURED)
        if creative_id is not None:
            subject = f"creative={creative_id} revision={creative_revision_id}"
        else:
            subject = f"template={template_id} revision={revision_id}" if brand_id is None else f"brand={brand_id}"
        owner = dict(template_id=template_id, revision_id=revision_id, brand_id=brand_id,
                     creative_id=creative_id, creative_revision_id=creative_revision_id)
        req = AIRequest(fm.model, fm.fallback, fm.effort, system, messages, schema, self.config.max_tokens)
        try:
            result = self.backend.complete(req)
        except AIError as exc:
            log.error("AI call failed: feature=%s %s model=%s: %s", feature, subject, fm.model, exc)
            self.last_call_id = self.calls.record(feature=feature, requested_model=fm.model, parts=[],
                                                  status="error", **owner).id
            raise
        parts = [CallPart(self.prices.require(p.model), p.usage) for p in result.parts]
        problems: list[str] = []
        if result.data is None:
            status = "refused" if result.stop_reason == "refusal" else "error"
        else:
            problems = validate(result.data)
            status = "invalid_output" if problems else "ok"
        logged = self.calls.record(feature=feature, requested_model=fm.model, parts=parts, status=status,
                                   request_id=result.request_id, **owner)
        self.last_call_id = logged.id
        log.info("AI call logged: feature=%s %s model=%s status=%s cost_micro_usd=%s request_id=%s",
                 feature, subject, fm.model, status, logged.cost_micro_usd, result.request_id)
        if problems:
            log.warning("AI output was not usable (%s): %s", subject, "; ".join(problems[:5]))
        if result.data is None:
            exc_type = AIRefused if status == "refused" else AIError
            raise exc_type(result.error or "The AI did not return a usable answer.")
        return result.data, problems, logged.cost_micro_usd
