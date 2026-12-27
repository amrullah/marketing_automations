"""SQLite access for providers, models, approved prices and listed models (ADR 0011). Rules live in service.py."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from ..costs.pricing import PRICE_FIELDS, ModelPrice
from ..storage.database import Database


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    api_format: str
    base_url: str | None
    api_key_env: str
    enabled: bool
    baseline_at: str | None


@dataclass(frozen=True)
class Model:
    id: str
    provider_id: str
    label: str
    image_input: bool
    strict_output: bool
    effort_levels: list[str]
    max_output_tokens: int
    fallback_model_id: str | None
    accepted_names: list[str]
    enabled: bool


@dataclass(frozen=True)
class ApprovedPrice:
    model_id: str
    prices: dict[str, float]
    peak_rate: bool
    source: str
    source_url: str | None
    approved_at: str

    def as_model_price(self) -> ModelPrice:
        return ModelPrice(self.model_id, self.approved_at[:10], **self.prices, peak_rate=self.peak_rate)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _provider(row: sqlite3.Row) -> Provider:
    return Provider(row["id"], row["label"], row["api_format"], row["base_url"], row["api_key_env"],
                    bool(row["enabled"]), row["baseline_at"])


def _model(row: sqlite3.Row) -> Model:
    return Model(row["id"], row["provider_id"], row["label"], bool(row["image_input"]), bool(row["strict_output"]),
                 json.loads(row["effort_levels"]), row["max_output_tokens"], row["fallback_model_id"],
                 json.loads(row["accepted_names"]), bool(row["enabled"]))


def _price(row: sqlite3.Row) -> ApprovedPrice:
    return ApprovedPrice(row["model_id"], {f: row[f] for f in PRICE_FIELDS}, bool(row["peak_rate"]), row["source"],
                         row["source_url"], row["approved_at"])


class CatalogueRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def _all(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with closing(self._db.connect()) as conn:
            return conn.execute(sql, args).fetchall()

    # ---- providers
    def providers(self) -> list[Provider]:
        return [_provider(r) for r in self._all("SELECT * FROM ai_providers ORDER BY rowid")]

    def provider(self, provider_id: str) -> Provider | None:
        rows = self._all("SELECT * FROM ai_providers WHERE id = ?", (provider_id,))
        return _provider(rows[0]) if rows else None

    def save_provider(self, p: Provider) -> None:
        """Insert or update. `baseline_at` belongs to the price check and is never changed here."""
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO ai_providers (id, label, api_format, base_url, api_key_env, enabled, updated_at)"
                " VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET label = excluded.label,"
                " api_format = excluded.api_format, base_url = excluded.base_url, api_key_env = excluded.api_key_env,"
                " enabled = excluded.enabled, updated_at = excluded.updated_at",
                (p.id, p.label, p.api_format, p.base_url, p.api_key_env, p.enabled, now()))

    # ---- models
    def models(self) -> list[Model]:
        return [_model(r) for r in self._all("SELECT * FROM ai_models ORDER BY rowid")]

    def model(self, model_id: str) -> Model | None:
        rows = self._all("SELECT * FROM ai_models WHERE id = ?", (model_id,))
        return _model(rows[0]) if rows else None

    def save_model(self, m: Model, first_price: ApprovedPrice | None = None) -> None:
        """Insert or update. A new model and its first price are saved together (ADR 0011 #2)."""
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO ai_models (id, provider_id, label, image_input, strict_output, effort_levels,"
                " max_output_tokens, fallback_model_id, accepted_names, enabled, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET label = excluded.label, image_input = excluded.image_input,"
                " strict_output = excluded.strict_output, effort_levels = excluded.effort_levels,"
                " max_output_tokens = excluded.max_output_tokens, fallback_model_id = excluded.fallback_model_id,"
                " accepted_names = excluded.accepted_names, enabled = excluded.enabled, updated_at = excluded.updated_at",
                (m.id, m.provider_id, m.label, m.image_input, m.strict_output, json.dumps(m.effort_levels),
                 m.max_output_tokens, m.fallback_model_id, json.dumps(m.accepted_names), m.enabled, now()))
            if first_price is not None:
                self._insert_price(conn, first_price)

    # ---- prices (append-only)
    @staticmethod
    def _insert_price(conn: sqlite3.Connection, p: ApprovedPrice) -> None:
        conn.execute(
            f"INSERT INTO model_prices (model_id, {', '.join(PRICE_FIELDS)}, peak_rate, source, source_url, approved_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (p.model_id, *(p.prices[f] for f in PRICE_FIELDS), p.peak_rate, p.source, p.source_url, p.approved_at))

    def add_prices(self, prices: list[ApprovedPrice]) -> None:
        with closing(self._db.connect()) as conn, conn:
            for p in prices:
                self._insert_price(conn, p)

    def has_prices(self) -> bool:
        return bool(self._all("SELECT 1 FROM model_prices LIMIT 1"))

    def price_history(self, model_id: str) -> list[ApprovedPrice]:
        """Newest first: the first one is the current price."""
        return [_price(r) for r in self._all("SELECT * FROM model_prices WHERE model_id = ? ORDER BY id DESC", (model_id,))]

    def current_price(self, model_id: str) -> ApprovedPrice | None:
        rows = self._all("SELECT * FROM model_prices WHERE model_id = ? ORDER BY id DESC LIMIT 1", (model_id,))
        return _price(rows[0]) if rows else None

    def current_prices(self) -> dict[str, ApprovedPrice]:
        rows = self._all("SELECT * FROM model_prices WHERE id IN (SELECT MAX(id) FROM model_prices GROUP BY model_id)")
        return {r["model_id"]: _price(r) for r in rows}

    # ---- models seen in the price lists (ADR 0011 #9)
    def listed(self, provider_id: str) -> dict[str, str]:
        rows = self._all("SELECT name, state FROM listed_models WHERE provider_id = ?", (provider_id,))
        return {r["name"]: r["state"] for r in rows}

    def add_listed(self, provider_id: str, states: dict[str, str], *, baseline: bool = False) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.executemany("INSERT INTO listed_models (provider_id, name, state, first_seen_at) VALUES (?,?,?,?)",
                             [(provider_id, name, state, now()) for name, state in sorted(states.items())])
            if baseline:
                conn.execute("UPDATE ai_providers SET baseline_at = ? WHERE id = ?", (now(), provider_id))

    def suggestions(self) -> list[tuple[str, str]]:
        """Suggested models that were not added since. "Added" follows from ai_models."""
        rows = self._all(
            "SELECT l.provider_id, l.name FROM listed_models l JOIN ai_providers p ON p.id = l.provider_id"
            " WHERE l.state = 'suggested' AND p.enabled = 1 AND l.name NOT IN (SELECT id FROM ai_models)"
            " ORDER BY l.first_seen_at, l.provider_id, l.name")
        return [(r["provider_id"], r["name"]) for r in rows]

    def dismiss(self, provider_id: str, name: str) -> bool:
        with closing(self._db.connect()) as conn, conn:
            cur = conn.execute("UPDATE listed_models SET state = 'dismissed' WHERE provider_id = ? AND name = ?"
                               " AND state = 'suggested'", (provider_id, name))
        return cur.rowcount > 0
