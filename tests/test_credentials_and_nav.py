import os

import anthropic
import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import NO_CREDENTIALS_MESSAGE, AIError, AIRequest, AnthropicBackend
from marketing_automations.api import app as app_module
from marketing_automations.api.app import create_app, get_app
from tests.fakes import DRAFTS


@pytest.fixture
def no_credentials(monkeypatch, tmp_path):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))  # no ~/.config/anthropic profile
    monkeypatch.setattr(app_module.Path, "home", classmethod(lambda cls: tmp_path))


REQ = AIRequest("claude-opus-5-5", "claude-opus-4-8", "high", "sys", [{"role": "user", "content": "x"}], {}, 100)


def test_missing_credentials_is_a_readable_error_not_a_crash(no_credentials):
    with pytest.raises(AIError, match="ANTHROPIC_API_KEY"):
        AnthropicBackend(client=anthropic.Anthropic()).complete(REQ)


def test_no_credentials_means_ai_not_configured(no_credentials, settings):
    c = TestClient(create_app(settings))
    assert c.get("/api/builder/meta").json()["ai_configured"] is False
    r = c.post(DRAFTS, json={"style": "minimal_product", "prompt": "x"})
    assert r.status_code == 422 and "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_key_in_environment_means_configured(no_credentials, monkeypatch, settings):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert TestClient(create_app(settings)).get("/api/builder/meta").json()["ai_configured"] is True


def test_get_app_reads_dotenv_file_but_real_env_wins(no_credentials, monkeypatch, tmp_path, settings):
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-from-file\nOTHER_SETTING=file\n")
    monkeypatch.setenv("MARKETING_AUTOMATIONS_ROOT", str(root))
    monkeypatch.setenv("OTHER_SETTING", "real-env")
    monkeypatch.setenv("MARKETING_AUTOMATIONS_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "placeholder")  # so teardown removes what load_dotenv sets
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    app = get_app()
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-ant-from-file"
    assert os.environ["OTHER_SETTING"] == "real-env"
    assert TestClient(app).get("/api/builder/meta").json()["ai_configured"] is True


@pytest.mark.parametrize("path", ["/", "/builder"])
def test_both_pages_have_the_top_nav(settings, path):
    page = TestClient(create_app(settings)).get(path).text
    assert '<nav class="topnav">' in page and 'href="/builder"' in page and 'href="/"' in page
    assert page.count('class="active"') == 1
