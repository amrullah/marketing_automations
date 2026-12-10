"""AI backend interface and the Anthropic implementation (ADR 0002 #9).

Rounds are stateless; the endpoint is synchronous (FastAPI runs it in a worker thread). Streaming +
get_final_message avoids HTTP timeouts on long outputs. Refusal fallback is enabled server-side.
"""

import json
import logging
from dataclasses import dataclass, field
import os
from typing import Protocol

import anthropic
from dotenv import load_dotenv

from ..costs.pricing import Usage


load_dotenv()

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
NO_CREDENTIALS_MESSAGE = (
    "The AI isn't set up: no Anthropic credentials were found. Put ANTHROPIC_API_KEY=... in the .env file "
    "in the project folder and restart the app."
)


class AIError(Exception):
    """The AI call failed (network, API error, or an unusable response)."""


class AIRefused(AIError):
    pass


@dataclass(frozen=True)
class AIRequest:
    model: str
    fallback_model: str
    effort: str
    system: str
    messages: list[dict]
    schema: dict
    max_tokens: int


@dataclass(frozen=True)
class UsagePart:
    """Tokens served by one model; a call rescued by the fallback has several parts."""

    model: str
    usage: Usage


@dataclass
class AIResult:
    data: dict | None  # parsed structured output; None when the response was unusable
    parts: list[UsagePart]
    request_id: str | None = None
    stop_reason: str | None = None
    error: str | None = None  # why data is None


class AIBackend(Protocol):
    def complete(self, request: AIRequest) -> AIResult: ...


def describe_credentials(client) -> str:
    """Which credential the client will use, masked: enough to spot a wrong or stale key, never the secret."""
    for name in ("api_key", "auth_token"):
        value = getattr(client, name, None)
        if value:
            return f"{name}={value[:10]}...(len {len(value)})"
    return "none (no api_key/auth_token; a profile from `ant auth login` may apply)"


def _request_context(client, request: "AIRequest") -> str:
    return (
        f"model={request.model} fallback={request.fallback_model} effort={request.effort} "
        f"max_tokens={request.max_tokens} messages={len(request.messages)} system_chars={len(request.system)} "
        f"base_url={getattr(client, 'base_url', '?')} credentials={describe_credentials(client)}"
    )


def _parts_from_usage(usage, requested_model: str, fallback_model: str | None = None) -> list[UsagePart]:
    iterations = [i for i in (getattr(usage, "iterations", None) or []) if i.type in ("message", "fallback_message")]
    if iterations:
        out = []
        for it in iterations:
            cc = it.cache_creation
            w5 = cc.ephemeral_5m_input_tokens if cc else it.cache_creation_input_tokens
            w1 = cc.ephemeral_1h_input_tokens if cc else 0
            # The API may leave `model` empty on an iteration: then the type says who served it.
            model = it.model or (fallback_model if it.type == "fallback_message" and fallback_model else requested_model)
            out.append(UsagePart(model, Usage(it.input_tokens, it.output_tokens, w5, w1, it.cache_read_input_tokens)))
        return out
    cc = usage.cache_creation
    w5 = cc.ephemeral_5m_input_tokens if cc else (usage.cache_creation_input_tokens or 0)
    w1 = cc.ephemeral_1h_input_tokens if cc else 0
    return [UsagePart(requested_model, Usage(usage.input_tokens, usage.output_tokens, w5, w1,
                                             usage.cache_read_input_tokens or 0))]


@dataclass
class AnthropicBackend:
    client: anthropic.Anthropic = field(default_factory=anthropic.Anthropic)

    def complete(self, request: AIRequest) -> AIResult:
        try:
            with self.client.beta.messages.stream(
                model=request.model,
                max_tokens=request.max_tokens,
                system=[{"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}],
                messages=request.messages,
                output_config={"effort": request.effort, "format": {"type": "json_schema", "schema": request.schema}},
                betas=[FALLBACK_BETA],
                fallbacks=[{"model": request.fallback_model}],
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.APIStatusError as exc:
            log.error("------Super stuff-----")
            log.error(os.getenv("ANTHROPIC_API_KEY"))
            log.error(
                "Anthropic API error: status=%s type=%s request_id=%s message=%r %s",
                exc.status_code, type(exc).__name__, getattr(exc, "request_id", None), exc.message,
                _request_context(self.client, request),
            )
            raise AIError(f"The AI service returned an error ({exc.status_code}): {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            log.error("Anthropic connection error: %s: %s %s", type(exc).__name__, exc,
                      _request_context(self.client, request))
            raise AIError("Could not reach the AI service. Check the internet connection and try again.") from exc
        except TypeError as exc:
            # The SDK validates credentials lazily, when the request is built.
            if "authentication method" in str(exc):
                log.error("Anthropic credentials missing: %s", _request_context(self.client, request))
                raise AIError(NO_CREDENTIALS_MESSAGE) from exc
            raise

        parts = _parts_from_usage(msg.usage, request.model, request.fallback_model)
        log.info("Anthropic call done: stop_reason=%s request_id=%s served_by=%s",
                 msg.stop_reason, getattr(msg, "_request_id", None), [p.model for p in parts])
        result = AIResult(None, parts, getattr(msg, "_request_id", None), msg.stop_reason)
        if msg.stop_reason == "refusal":
            result.error = "The AI declined this request."
            return result
        if msg.stop_reason == "max_tokens":
            result.error = "The AI's answer was cut off before it finished."
            return result
        text = next((b.text for b in msg.content if b.type == "text"), "")
        try:
            result.data = json.loads(text)
        except json.JSONDecodeError:
            result.error = "The AI's answer was not valid JSON."
        return result
