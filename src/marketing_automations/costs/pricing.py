"""Price list loading and cost calculation. Costs are computed by the tool, never by the AI."""

import tomllib
from dataclasses import dataclass, asdict
from pathlib import Path

_FIELDS = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")


class PriceError(Exception):
    pass


class MissingPrice(PriceError):
    """The model is not in prices.toml, so no AI call may be made with it."""


@dataclass(frozen=True)
class ModelPrice:
    model: str
    effective_from: str
    input: float  # USD per million tokens
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float

    def snapshot(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0  # thinking counts as output
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0
    cache_read_tokens: int = 0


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
                    **{f: float(entry[f]) for f in _FIELDS},
                )
            except KeyError as exc:
                raise PriceError(f"Price for '{model}' is missing {exc}") from exc
        return cls(prices)

    def require(self, model: str) -> ModelPrice:
        try:
            return self._prices[model]
        except KeyError:
            raise MissingPrice(f"No price for model '{model}' in prices.toml; add it before making AI calls") from None

    def has(self, model: str) -> bool:
        return model in self._prices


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
