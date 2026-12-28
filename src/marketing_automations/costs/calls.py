"""ai_calls log: every AI call, including failed and retried ones, with the prices it was charged at."""

import json
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from ..storage.database import Database
from .pricing import Cost, ModelPrice, Usage, cost_fields, cost_micro_usd

FEATURES = ("template_create", "template_edit", "template_suggest", "brand_font_suggest", "creative_critique")
STATUSES = ("ok", "invalid_output", "refused", "error", "unknown_model")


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
    cost_micro_usd: Cost
    status: str


# A total is marked if any call in it is marked (ADR 0011 #11).
_TOTAL = ("COALESCE(SUM(cost_micro_usd), 0) AS cost, COALESCE(MAX(cost_up_to), 0) AS up_to,"
          " COALESCE(MAX(cost_estimated), 0) AS estimated")


def _cost(row) -> Cost:
    return Cost(row["cost"], row["up_to"], row["estimated"])


def _with_cost(row) -> dict:
    return {**{k: row[k] for k in row.keys() if k not in ("cost", "up_to", "estimated")}, **cost_fields("cost", _cost(row))}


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
        estimated: bool = False,
    ) -> LoggedCall:
        if feature not in FEATURES:
            raise ValueError(f"Unknown feature {feature!r}")
        if status not in STATUSES:
            raise ValueError(f"Unknown status {status!r}")
        cost = Cost(sum(cost_micro_usd(p.price, p.usage) for p in parts),
                    up_to=any(p.price.peak_rate for p in parts), estimated=estimated)
        total = lambda attr: sum(getattr(p.usage, attr) for p in parts)  # noqa: E731
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._db.connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO ai_calls (created_at, feature, template_id, revision_id, brand_id, requested_model,"
                " serving_models, input_tokens, output_tokens, cache_write_5m_tokens, cache_write_1h_tokens,"
                " cache_read_tokens, prices, cost_micro_usd, status, request_id, creative_id, creative_revision_id,"
                " cost_up_to, cost_estimated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    now, feature, template_id, revision_id, brand_id, requested_model,
                    json.dumps([p.price.model for p in parts]),
                    total("input_tokens"), total("output_tokens"), total("cache_write_5m_tokens"),
                    total("cache_write_1h_tokens"), total("cache_read_tokens"),
                    json.dumps([p.price.snapshot() for p in parts]),
                    int(cost), status, request_id, creative_id, creative_revision_id, cost.up_to, cost.estimated,
                ),
            )
            call_id = cur.lastrowid
        return LoggedCall(call_id, now, feature, template_id, cost, status)

    def cost_of(self, call_id: int) -> Cost:
        with closing(self._db.connect()) as conn:
            return _cost(conn.execute(f"SELECT {_TOTAL} FROM ai_calls WHERE id = ?", (call_id,)).fetchone())

    def total_for_creative(self, creative_id: str) -> Cost:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                f"SELECT {_TOTAL} FROM ai_calls WHERE creative_id = ?", (creative_id,)
            ).fetchone()
        return _cost(row)

    def total_for_template(self, template_id: str) -> Cost:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                f"SELECT {_TOTAL} FROM ai_calls WHERE template_id = ?", (template_id,)
            ).fetchone()
        return _cost(row)

    def per_template(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                f"SELECT template_id, COUNT(*) AS calls, {_TOTAL} FROM ai_calls"
                " WHERE template_id IS NOT NULL GROUP BY template_id ORDER BY cost DESC"
            ).fetchall()
        return [_with_cost(r) for r in rows]

    def per_month(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                f"SELECT substr(created_at, 1, 7) AS month, COUNT(*) AS calls, {_TOTAL}"
                " FROM ai_calls GROUP BY month ORDER BY month DESC"
            ).fetchall()
        return [_with_cost(r) for r in rows]

    def for_template(self, template_id: str) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT id, created_at, feature, requested_model, cost_micro_usd AS cost,"
                " cost_up_to AS up_to, cost_estimated AS estimated, status FROM ai_calls"
                " WHERE template_id = ? ORDER BY id",
                (template_id,),
            ).fetchall()
        return [_with_cost(r) for r in rows]

    # ---- brands (ADR 0003 #11)
    def total_for_brand(self, brand_id: str) -> Cost:
        with closing(self._db.connect()) as conn:
            row = conn.execute(
                f"SELECT {_TOTAL} FROM ai_calls WHERE brand_id = ?", (brand_id,)
            ).fetchone()
        return _cost(row)

    def per_brand(self) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                f"SELECT brand_id, COUNT(*) AS calls, {_TOTAL} FROM ai_calls"
                " WHERE brand_id IS NOT NULL GROUP BY brand_id ORDER BY cost DESC"
            ).fetchall()
        return [_with_cost(r) for r in rows]

    def for_brand(self, brand_id: str) -> list[dict]:
        with closing(self._db.connect()) as conn:
            rows = conn.execute(
                "SELECT id, created_at, feature, requested_model, cost_micro_usd AS cost,"
                " cost_up_to AS up_to, cost_estimated AS estimated, status FROM ai_calls"
                " WHERE brand_id = ? ORDER BY id",
                (brand_id,),
            ).fetchall()
        return [_with_cost(r) for r in rows]
