"""Adapter for the OpenAI format (Chat Completions), used by OpenAI and DeepSeek (ADR 0011 #5, #6)."""

import logging

import openai

from ..costs.pricing import Usage
from .backend import AIError, AIRequest, AIResult, UsagePart, describe_credentials, finish, limited
from .structure import with_structure

log = logging.getLogger(__name__)


def _messages(system: str, messages: list[dict]) -> list[dict]:
    def block(b: dict) -> dict:
        if b["type"] != "image":
            return b
        return {"type": "image_url", "image_url": {"url": f"data:{b['media_type']};base64,{b['data']}"}}
    return [{"role": "system", "content": system}] + [
        m if isinstance(m["content"], str) else {**m, "content": [block(b) for b in m["content"]]} for m in messages]


def _usage(u) -> Usage:
    """The format counts cached tokens as part of the prompt, so they are taken out to avoid charging them twice."""
    details = getattr(u, "prompt_tokens_details", None)
    cached = getattr(details, "cached_tokens", None) or getattr(u, "prompt_cache_hit_tokens", None) or 0
    written = getattr(details, "cache_write_tokens", None) or 0
    return Usage(max(0, u.prompt_tokens - cached - written), u.completion_tokens, written, 0, cached)


class OpenAIBackend:
    def __init__(self, client: openai.OpenAI, *, legacy_max_tokens: bool = False) -> None:
        """`legacy_max_tokens`: OpenAI renamed its output limit; DeepSeek and most others kept `max_tokens`."""
        self.client = client
        self._limit = "max_tokens" if legacy_max_tokens else "max_completion_tokens"

    def _context(self, request: AIRequest) -> str:
        return (f"model={request.model} effort={request.effort} max_tokens={request.max_tokens} "
                f"messages={len(request.messages)} base_url={self.client.base_url} "
                f"credentials={describe_credentials(self.client)}")

    def complete(self, request: AIRequest) -> AIResult:
        options: dict = {self._limit: request.max_tokens}
        if request.effort:
            options["reasoning_effort"] = request.effort
        if request.strict_output:
            system = request.system
            options["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "answer", "strict": True, "schema": request.schema}}
        else:
            system = with_structure(request.system, request.schema)
            options["response_format"] = {"type": "json_object"}
        try:
            answer = limited(self.client, request).chat.completions.create(
                model=request.model, messages=_messages(system, request.messages), **options)
        except openai.APIStatusError as exc:
            log.error("OpenAI-format API error: status=%s type=%s request_id=%s message=%r %s", exc.status_code,
                      type(exc).__name__, exc.request_id, exc.message, self._context(request))
            raise AIError(f"The AI service returned an error ({exc.status_code}): {exc.message}") from exc
        except openai.APIConnectionError as exc:
            log.error("OpenAI-format connection error: %s: %s %s", type(exc).__name__, exc, self._context(request))
            raise AIError("Could not reach the AI service. Check the internet connection and try again.") from exc

        choice = answer.choices[0]
        parts = [UsagePart(answer.model or request.model, _usage(answer.usage))]
        log.info("OpenAI-format call done: finish_reason=%s request_id=%s served_by=%s",
                 choice.finish_reason, answer.id, answer.model)
        result = AIResult(None, parts, answer.id, choice.finish_reason)
        if choice.message.refusal or choice.finish_reason == "content_filter":
            result.stop_reason, result.error = "refusal", "The AI declined this request."
            return result
        if choice.finish_reason == "length":
            result.stop_reason, result.error = "max_tokens", "The AI's answer was cut off before it finished."
            return result
        return finish(result, choice.message.content or "")
