"""AI backend interface and the adapter for the Anthropic format (ADR 0002 #9, ADR 0011 #5).

Messages are provider-neutral: an image is {"type": "image", "media_type": ..., "data": <base64>}. Each adapter
converts them, and turns the reported token counts into our five categories.

Rounds are stateless; the endpoint is synchronous (FastAPI runs it in a worker thread). Streaming +
get_final_message avoids HTTP timeouts on long outputs. Refusal fallback is enabled server-side.
"""

import logging
from dataclasses import dataclass, field
from typing import Protocol

import anthropic
from dotenv import load_dotenv

from ..costs.pricing import Usage
from .structure import parse_answer, with_structure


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


class AINotConfigured(Exception):
    """The call cannot be made as things are set up. Raised before anything is sent, so nothing is paid or logged."""


@dataclass(frozen=True)
class AIRequest:
    model: str
    fallback_model: str | None
    effort: str | None
    system: str
    messages: list[dict]
    schema: dict
    max_tokens: int
    provider_id: str = "anthropic"
    strict_output: bool = True  # False: the model does not enforce `schema`, so it is described in the prompt
    time_limit: float | None = None  # seconds without an answer; set: the SDK never resends (ADR 0012 #3)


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
    not_json: bool = False  # the model answered, but not with a JSON object


def limited(client, request: AIRequest):
    """The client for this request. A time-limited one is sent once, so nothing is paid for twice unnoticed."""
    if request.time_limit is None:
        return client
    return client.with_options(timeout=request.time_limit, max_retries=0)


class AIBackend(Protocol):
    def complete(self, request: AIRequest) -> AIResult: ...


def describe_credentials(client) -> str:
    """Which credential the client will use, masked: enough to spot a wrong or stale key, never the secret."""
    for name in ("api_key", "auth_token"):
        value = getattr(client, name, None)
        if value:
            return f"{name}={value[:3]}...(len {len(value)})"
    return "none (no api_key/auth_token; a profile from `ant auth login` may apply)"


def _request_context(client, request: "AIRequest") -> str:
    return (
        f"model={request.model} fallback={request.fallback_model} effort={request.effort} "
        f"max_tokens={request.max_tokens} messages={len(request.messages)} system_chars={len(request.system)} "
        f"base_url={getattr(client, 'base_url', '?')} credentials={describe_credentials(client)}"
    )


def finish(result: AIResult, text: str) -> AIResult:
    """Read the JSON answer into the result."""
    result.data = parse_answer(text)
    if result.data is None:
        result.error, result.not_json = "The AI's answer was not valid JSON.", True
    return result


def _anthropic_messages(messages: list[dict]) -> list[dict]:
    def block(b: dict) -> dict:
        if b["type"] != "image":
            return b
        return {"type": "image", "source": {"type": "base64", "media_type": b["media_type"], "data": b["data"]}}
    return [m if isinstance(m["content"], str) else {**m, "content": [block(b) for b in m["content"]]} for m in messages]


def _parts_from_usage(usage, requested_model: str, fallback_model: str | None = None,
                      served_model: str | None = None) -> list[UsagePart]:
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
    return [UsagePart(served_model or requested_model, Usage(usage.input_tokens, usage.output_tokens, w5, w1,
                                             usage.cache_read_input_tokens or 0))]


@dataclass
class AnthropicBackend:
    client: anthropic.Anthropic = field(default_factory=anthropic.Anthropic)

    def complete(self, request: AIRequest) -> AIResult:
        output_config: dict = {"effort": request.effort} if request.effort else {}
        system, options = request.system, {}
        if request.strict_output:
            output_config["format"] = {"type": "json_schema", "schema": request.schema}
        else:
            system = with_structure(system, request.schema)
        if output_config:
            options["output_config"] = output_config
        if request.fallback_model:
            options |= {"betas": [FALLBACK_BETA], "fallbacks": [{"model": request.fallback_model}]}
        try:
            with limited(self.client, request).beta.messages.stream(
                model=request.model,
                max_tokens=request.max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=_anthropic_messages(request.messages),
                **options,
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.APIStatusError as exc:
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

        parts = _parts_from_usage(msg.usage, request.model, request.fallback_model, getattr(msg, "model", None))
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
        return finish(result, text)
