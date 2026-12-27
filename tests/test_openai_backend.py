"""The OpenAI-format connection, used by OpenAI and DeepSeek (ADR 0011 #5, #6, #10). Fake client: no network."""

import json
from types import SimpleNamespace as NS

import httpx2 as httpx
import openai
import pytest

from marketing_automations.ai.backend import AIError, AIRequest
from marketing_automations.ai.config import FeatureModel
from marketing_automations.ai.openai_backend import OpenAIBackend
from marketing_automations.ai.priced import PricedAI
from marketing_automations.costs.calls import CallLog
from marketing_automations.costs.pricing import ModelPrice, PriceList
from marketing_automations.storage.database import Database

SCHEMA = {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"], "additionalProperties": False}
PROMPT = [{"role": "user", "content": [
    {"type": "image", "media_type": "image/png", "data": "QUJD"}, {"type": "text", "text": "Say hi"}]}]


class FakeClient:
    def __init__(self, *answers):
        self.sent, self.answers = [], list(answers)
        self.api_key, self.base_url = "sk-THESECRET", "https://api.example/v1"
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.sent.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def usage(prompt=1000, completion=200, cached=0, written=0, **extra):
    return NS(prompt_tokens=prompt, completion_tokens=completion,
              prompt_tokens_details=NS(cached_tokens=cached, cache_write_tokens=written), **extra)


def answer(content='{"word": "hi"}', model="gpt-x", finish="stop", refusal=None, u=None):
    return NS(id="req_1", model=model, usage=u or usage(),
              choices=[NS(finish_reason=finish, message=NS(content=content, refusal=refusal))])


def request(model="gpt-x", strict=True, effort="low"):
    return AIRequest(model, None, effort, "Be brief.", PROMPT, SCHEMA, 500, strict_output=strict)


def priced(tmp_path, client, model="gpt-x", strict=True, legacy=False):
    price = ModelPrice(model, "2026-12-01", 2.0, 10.0, 0, 0, 0.5)
    config = NS(for_feature=lambda f: FeatureModel(model, "low", None, strict_output=strict), max_tokens=500)
    calls = CallLog(Database(tmp_path / "x.db"))
    return PricedAI(calls, PriceList({model: price}), OpenAIBackend(client, legacy_max_tokens=legacy), config)


def call(ai):
    return ai.call("template_edit", PROMPT, SCHEMA, lambda d: [], system="Be brief.", template_id="t")


@pytest.mark.parametrize("model, strict, served", [("gpt-x", True, "gpt-x-2026-04-23"), ("deepseek-flash", False, "deepseek-flash")])
def test_openai_format_answer_and_cost(tmp_path, model, strict, served):
    client = FakeClient(answer(model=served, u=usage(1000, 200, cached=400)))
    data, problems, cost = call(priced(tmp_path, client, model, strict))
    assert data == {"word": "hi"} and problems == []
    assert cost == 600 * 2 + 400 * 0.5 + 200 * 10


def test_cached_tokens_not_charged_twice():
    result = OpenAIBackend(FakeClient(answer(u=usage(1000, 200, cached=400, written=100)))).complete(request())
    u = result.parts[0].usage
    assert (u.input_tokens, u.cache_read_tokens, u.cache_write_5m_tokens, u.output_tokens) == (500, 400, 100, 200)


def test_deepseeks_own_cache_field_is_understood():
    u = NS(prompt_tokens=1000, completion_tokens=1, prompt_tokens_details=None, prompt_cache_hit_tokens=300)
    got = OpenAIBackend(FakeClient(answer(u=u))).complete(request()).parts[0].usage
    assert (got.input_tokens, got.cache_read_tokens) == (700, 300)


def test_openai_request_enforces_the_structure_and_converts_images():
    client = FakeClient(answer())
    OpenAIBackend(client).complete(request())
    [sent] = client.sent
    assert sent["response_format"]["json_schema"] == {"name": "answer", "strict": True, "schema": SCHEMA}
    assert sent["max_completion_tokens"] == 500 and "max_tokens" not in sent and sent["reasoning_effort"] == "low"
    assert sent["messages"][0] == {"role": "system", "content": "Be brief."}
    assert sent["messages"][1]["content"] == [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}, {"type": "text", "text": "Say hi"}]


def test_a_model_without_enforced_structure_gets_it_in_the_prompt():
    client = FakeClient(answer())
    OpenAIBackend(client, legacy_max_tokens=True).complete(request(strict=False, effort=None))
    [sent] = client.sent
    assert sent["response_format"] == {"type": "json_object"} and sent["max_tokens"] == 500
    assert json.dumps(SCHEMA) in sent["messages"][0]["content"] and "JSON" in sent["messages"][0]["content"]
    assert "reasoning_effort" not in sent


@pytest.mark.parametrize("content", ["   ", "not json", '{"wrong": 1}', '["word"]'])
def test_broken_answers_without_enforced_structure_become_retryable_problems(tmp_path, content):
    ai = priced(tmp_path, FakeClient(answer(content)), strict=False)
    data, problems, cost = call(ai)
    assert problems and cost > 0
    assert ai.calls.for_template("t")[0]["status"] == "invalid_output"


@pytest.mark.parametrize("a, reason, text", [
    (answer(None, refusal="I can't"), "refusal", "declined"), (answer("", finish="content_filter"), "refusal", "declined"),
    (answer('{"wo', finish="length"), "max_tokens", "cut off")])
def test_refused_and_cut_off_answers(a, reason, text):
    result = OpenAIBackend(FakeClient(a)).complete(request())
    assert result.data is None and result.stop_reason == reason and text in result.error and result.parts


def test_errors_are_readable_and_never_log_the_key(caplog):
    req = httpx.Request("POST", "https://api.example/v1")
    exc = openai.AuthenticationError("bad key", response=httpx.Response(401, request=req), body=None)
    with pytest.raises(AIError, match="401"):
        OpenAIBackend(FakeClient(exc)).complete(request())
    assert "THESECRET" not in caplog.text and "status=401" in caplog.text
