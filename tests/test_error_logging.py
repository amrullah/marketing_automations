import logging
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from marketing_automations.ai.backend import AnthropicBackend, describe_credentials
from marketing_automations.api.app import create_app

SECRET = "sk-ant-api03-THISISTHEFULLSECRETKEYVALUE"


def _stub_client(exc):
    def stream(**kwargs):
        raise exc

    return SimpleNamespace(api_key=SECRET, auth_token=None, base_url="https://api.anthropic.com",
                           beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))


def _auth_error():
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    resp = httpx2.Response(401, request=req, headers={"request-id": "req_test123"})
    return anthropic.AuthenticationError("401 invalid x-api-key", response=resp,
                                         body={"type": "error", "error": {"type": "authentication_error"}})


def test_credentials_are_masked():
    assert describe_credentials(SimpleNamespace(api_key=SECRET, auth_token=None)) == f"api_key=sk-ant-api...(len {len(SECRET)})"
    assert "none" in describe_credentials(SimpleNamespace(api_key=None, auth_token=None))


def test_ai_401_logs_traceback_and_context_but_never_the_secret(settings, caplog):
    caplog.set_level(logging.INFO, logger="marketing_automations")
    c = TestClient(create_app(settings, backend=AnthropicBackend(client=_stub_client(_auth_error()))))
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"})
    assert r.status_code == 502

    text = "\n".join(rec.getMessage() for rec in caplog.records)
    # one-line context from the backend: what was called, with what, and the API's own diagnosis
    assert "status=401" in text and "AuthenticationError" in text and "model=claude-opus-5-5" in text
    assert "fallback=claude-opus-4-8" in text and "effort=high" in text and "credentials=api_key=sk-ant-api...(len" in text
    # domain context from the service
    assert "feature=template_create" in text
    # full traceback, including the original exception chain, logged at the HTTP boundary
    boundary = [rec for rec in caplog.records if rec.getMessage().startswith("Builder request failed -> HTTP 502")]
    assert len(boundary) == 1 and boundary[0].levelno == logging.ERROR and boundary[0].exc_info
    assert boundary[0].exc_info[0].__name__ == "AIError"
    assert type(boundary[0].exc_info[1].__cause__).__name__ == "AuthenticationError"
    # privacy: no prompts, no full key anywhere in the logs
    assert SECRET not in text and "wallet" not in text


def test_user_errors_are_logged_without_traceback(settings, caplog):
    caplog.set_level(logging.INFO, logger="marketing_automations")
    c = TestClient(create_app(settings, use_default_backend=False))
    assert c.get("/api/builder/templates/nope").status_code == 404
    recs = [r for r in caplog.records if r.getMessage().startswith("Builder request failed -> HTTP 404")]
    assert len(recs) == 1 and recs[0].levelno == logging.WARNING and recs[0].exc_info is None


def test_setup_logging_is_idempotent_and_attaches_one_handler():
    from marketing_automations.logging_config import setup_logging
    logger = logging.getLogger("marketing_automations")
    before = list(logger.handlers)
    try:
        setup_logging(); setup_logging()
        assert len([h for h in logger.handlers if getattr(h, "_ma_handler", False)]) == 1
    finally:
        logger.handlers = before
        logger.propagate = True
