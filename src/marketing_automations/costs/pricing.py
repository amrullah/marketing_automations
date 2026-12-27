"""Prices and cost calculation. Costs are computed by the tool, never by the AI.

The app's prices are approved by the owner and live in the catalogue (ADR 0011 #2). `PriceList` reads prices.toml,
which only fills an empty price table.
"""

import tomllib
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Protocol

PRICE_FIELDS = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")


class PriceError(Exception):
    pass


class MissingPrice(PriceError):
    """The model has no approved price, so no AI call may be made with it."""

    def __init__(self, model: str) -> None:
        super().__init__(f"There is no approved price for the model '{model}'. Add one on the Models and prices screen "
                         "(Settings → Models and prices), then try again.")


@dataclass(frozen=True)
class ModelPrice:
    model: str
    effective_from: str
    input: float  # USD per million tokens
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float
    peak_rate: bool = False  # the provider charges less at certain hours, so costs are an upper limit

    def snapshot(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0  # thinking counts as output
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0
    cache_read_tokens: int = 0


class Cost(int):
    """Micro-dollars plus how to read them: an upper limit, or an estimate. A sum keeps every mark of its parts."""

    up_to: bool
    estimated: bool

    def __new__(cls, value: int = 0, up_to: bool = False, estimated: bool = False) -> "Cost":
        cost = super().__new__(cls, value)
        cost.up_to, cost.estimated = bool(up_to), bool(estimated)
        return cost

    def __add__(self, other: int) -> "Cost":
        return Cost(int(self) + int(other), self.up_to or getattr(other, "up_to", False),
                    self.estimated or getattr(other, "estimated", False))

    __radd__ = __add__


def cost_fields(name: str, cost: int) -> dict:
    """A cost for an API answer: `<name>_micro_usd` with its two labels beside it (ADR 0011 #11)."""
    return {f"{name}_micro_usd": int(cost), f"{name}_up_to": getattr(cost, "up_to", False),
            f"{name}_estimated": getattr(cost, "estimated", False)}


class PriceSource(Protocol):
    """Where a call's price comes from: the catalogue in the app, a PriceList in small tests and scripts."""

    def require(self, model: str) -> ModelPrice: ...
    def has(self, model: str) -> bool: ...


class PriceList:
    def __init__(self, prices: dict[str, ModelPrice]) -> None:
        self._prices = prices

    @classmethod
    def load(cls, path: Path) -> "PriceList":
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise PriceError(f"Cannot read price list {path}: {exc}") from exc
        prices = {}
        for model, entry in data.get("models", {}).items():
            try:
                prices[model] = ModelPrice(
                    model=model,
                    effective_from=str(entry["effective_from"]),
                    **{f: float(entry[f]) for f in PRICE_FIELDS},
                )
            except KeyError as exc:
                raise PriceError(f"Price for '{model}' is missing {exc}") from exc
        return cls(prices)

    def require(self, model: str) -> ModelPrice:
        try:
            return self._prices[model]
        except KeyError:
            raise MissingPrice(model) from None

    def has(self, model: str) -> bool:
        return model in self._prices

    def all(self) -> list[ModelPrice]:
        return list(self._prices.values())


def cost_micro_usd(price: ModelPrice, usage: Usage) -> int:
    """Integer micro-dollars. $/MTok equals micro-$/token, so cost = tokens * price, rounded once."""
    total = (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_write_5m_tokens * price.cache_write_5m
        + usage.cache_write_1h_tokens * price.cache_write_1h
        + usage.cache_read_tokens * price.cache_read
    )
    return round(total)
