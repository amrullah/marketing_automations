"""Acceptance test: a database from before the model catalogue keeps its calls and costs (ADR 0011)."""

import sqlite3

from fastapi.testclient import TestClient

from marketing_automations.api.app import create_app
from marketing_automations.storage.migrate import _scripts, migrate


def test_migration_keeps_existing_calls_and_costs(settings):
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    migrate(conn, [s for s in _scripts() if s[0] <= 7])
    conn.execute("INSERT INTO ai_calls (created_at, feature, template_id, requested_model, serving_models, input_tokens,"
                 " output_tokens, cache_write_5m_tokens, cache_write_1h_tokens, cache_read_tokens, prices, cost_micro_usd,"
                 " status) VALUES ('2026-11-01T00:00:00+00:00','template_edit','old','m','[]',1,1,0,0,0,'[]',4321,'ok')")
    conn.commit(); conn.close()
    c = TestClient(create_app(settings, use_default_backend=False))
    month = c.get("/api/builder/costs").json()["per_month"]
    assert [(m["month"], m["cost_micro_usd"]) for m in month] == [("2026-11", 4321)]
    assert month[0]["cost_up_to"] is False and month[0]["cost_estimated"] is False
