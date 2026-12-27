"""Unit tests: choosing the adapter and key per provider (ADR 0011 #5), and the Anthropic request built from it."""

from types import SimpleNamespace as NS

import pytest

from marketing_automations.ai.backend import AINotConfigured, AIRequest, AnthropicBackend
from marketing_automations.ai.openai_backend import OpenAIBackend
from marketing_automations.ai.providers import ProviderBackends, build_backend
from marketing_automations.catalogue.repository import Provider
from marketing_automations.catalogue.service import Catalogue
from marketing_automations.storage.database import Database
from tests.fakes import FakePriceLists

SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
IMAGE = [{"role": "user", "content": [{"type": "image", "media_type": "image/png", "data": "QUJD"}]}]


@pytest.fixture
def catalogue(tmp_path):
    c = Catalogue(Database(tmp_path / "x.db"), FakePriceLists())
    c.seed(tmp_path / "none.toml")
    return c


@pytest.fixture
def keys(monkeypatch):
    for name in ("ANTHROPIC", "OPENAI", "DEEPSEEK", "OTHER"):
        monkeypatch.setenv(f"{name}_API_KEY", f"sk-{name.lower()}")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-anthropic")
    monkeypatch.setenv("OPENAI_ORG_ID", "org-mine"); monkeypatch.setenv("OPENAI_PROJECT_ID", "proj-mine")


def test_each_provider_gets_only_its_own_key(catalogue, keys):
    deepseek = build_backend(catalogue.provider("deepseek"))
    assert isinstance(deepseek, OpenAIBackend) and deepseek.client.api_key == "sk-deepseek"
    assert str(deepseek.client.base_url).startswith("https://api.deepseek.com")
    sent = str({**deepseek.client.default_headers})
    assert "org-mine" not in sent and "proj-mine" not in sent and "sk-openai" not in sent
    assert build_backend(catalogue.provider("openai")).client.api_key == "sk-openai"
    other = build_backend(Provider("other", "Other", "anthropic", "https://other.example", "OTHER_API_KEY", True, None))
    assert isinstance(other, AnthropicBackend) and other.client.api_key == "sk-other" and other.client.auth_token is None


def test_missing_key_affects_only_its_provider_and_names_the_variable(catalogue, keys, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    backends = ProviderBackends(catalogue)
    assert backends.configured("openai") and not backends.configured("deepseek") and not backends.configured("nope")
    with pytest.raises(AINotConfigured, match="DEEPSEEK_API_KEY"):
        backends.complete(AIRequest("m", None, None, "s", [], SCHEMA, 10, provider_id="deepseek"))


class FakeStream:
    def __init__(self, sent, model):
        self.sent, self.model = sent, model

    def __call__(self, **kwargs):
        self.sent.append(kwargs)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        usage = NS(iterations=None, cache_creation=None, cache_creation_input_tokens=0, cache_read_input_tokens=0,
                   input_tokens=10, output_tokens=5)
        return NS(usage=usage, model=self.model, stop_reason="end_turn", content=[NS(type="text", text="{}")])


def anthropic_call(**over):
    sent = []
    stream = FakeStream(sent, "claude-served")
    client = NS(api_key="k", auth_token=None, beta=NS(messages=NS(stream=stream)))
    req = AIRequest(**{**dict(model="claude-a", fallback_model="claude-b", effort="low", system="Sys", messages=IMAGE,
                              schema=SCHEMA, max_tokens=10), **over})
    return AnthropicBackend(client).complete(req), sent[0]


def test_anthropic_request_converts_images_and_reports_the_model_that_answered():
    result, sent = anthropic_call()
    assert sent["messages"][0]["content"][0]["source"] == {"type": "base64", "media_type": "image/png", "data": "QUJD"}
    assert sent["fallbacks"] == [{"model": "claude-b"}] and sent["output_config"]["effort"] == "low"
    assert result.parts[0].model == "claude-served"


def test_anthropic_request_leaves_out_what_the_model_does_not_have():
    _, sent = anthropic_call(fallback_model=None, effort=None, strict_output=False)
    assert not {"fallbacks", "betas", "output_config"} & set(sent)
    assert "JSON schema" in sent["system"][0]["text"]
