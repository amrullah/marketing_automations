"""ai_calls log: every AI call, including failed and retried ones, with the prices it was charged at."""

import json
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from ..storage.database import Database
from .pricing import ModelPrice, Usage, cost_micro_usd

FEATURES = ("template_create", "template_edit", "template_suggest", "brand_font_suggest", "creative_critique")
STATUSES = ("ok", "invalid_output", "refused", "error")


@dataclass(frozen=True)
class CallPart:
    """Tokens served by one model. A call served by a fallback model has several parts."""

    price: ModelPrice
    usage: Usage


@dataclass(frozen=True)
class LoggedCall:
    id: int
    created_at: str
    feature: str
    template_id: str | None
    cost_micro_usd: int
    status: str


class CallLog:
    def __init__(self, db: Database) -> None:
        self._db = db

    def record(
        self,
        *,
        feature: str,
        requested_model: str,
        parts: list[CallPart],
        status: str,
        template_id: str | None = None,
        revision_id: str | None = None,
        brand_id: str | None = None,
        request_id: str | None = None,
        creative_id: str | None = None,
        creative_revision_id: str | None = None,
    ) -> LoggedCall:
        if feature not in FEATURES:
            raise ValueError(f"Unknown feature {feature!r}")
        if status not in STATUSES:
            raise ValueError(f"Unknown status {status!r}")
        cost = sum(cost_micro_usd(p.price, p.usage) for p in parts)
        total = lambda attr: sum(getattr(p.usage, attr) for p in parts)  # noqa: E731
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._db.connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO ai_calls (created_at, feature, template_id, revision_id, brand_id, requested_model,"
                " serving_models, input_tokens, output_tokens, cache_write_5m_tokens, cache_write_1h_tokens,"
                " cache_read_tokens, prices, cost_micro_usd, status, request_id, creative_id, creative_revision_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    now, feature, template_id, revision_id, brand_id, requested_model,
                    json.dumps([p.price.model for p in parts]),
                    total("input_tokens"), total("output_tokens"), total("cache_write_5m_tokens"),
                    total("cache_write_1h_tokens"), total("cache_read_tokens"),
                    json.dumps([p.price.snapshot() for p in parts]),
                    cost, status, request_id, creative_id, creative_revision_id,
                ),
            )
            call_id = cur.lastrowid
        return LoggedCall(call_id, now, feature, template_id, cost, status)

    def total_for_creative(self, creative_id: str) -> int:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_micro_usd), 0) FROM ai_calls WHERE creative_id = ?", (creative_id,)
            ).fetchone()
        return row[0]

    def total_for_template(self, template_id: str) -> int:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_micro_usd), 0) FROM ai_calls WHERE template_id = ?", (template_id,)
            ).fetchone()
        return row[0]

    def per_template(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT template_id, COUNT(*) AS calls, SUM(cost_micro_usd) AS cost_micro_usd FROM ai_calls"
                " WHERE template_id IS NOT NULL GROUP BY template_id ORDER BY cost_micro_usd DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def per_month(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT substr(created_at, 1, 7) AS month, COUNT(*) AS calls, SUM(cost_micro_usd) AS cost_micro_usd"
                " FROM ai_calls GROUP BY month ORDER BY month DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def for_template(self, template_id: str) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT id, created_at, feature, requested_model, cost_micro_usd, status FROM ai_calls"
                " WHERE template_id = ? ORDER BY id",
                (template_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- brands (ADR 0003 #11)
    def total_for_brand(self, brand_id: str) -> int:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_micro_usd), 0) FROM ai_calls WHERE brand_id = ?", (brand_id,)
            ).fetchone()
        return row[0]

    def per_brand(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT brand_id, COUNT(*) AS calls, SUM(cost_micro_usd) AS cost_micro_usd FROM ai_calls"
                " WHERE brand_id IS NOT NULL GROUP BY brand_id ORDER BY cost_micro_usd DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def for_brand(self, brand_id: str) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT id, created_at, feature, requested_model, cost_micro_usd, status FROM ai_calls"
                " WHERE brand_id = ? ORDER BY id",
                (brand_id,),
            ).fetchall()
        return [dict(r) for r in rows]
