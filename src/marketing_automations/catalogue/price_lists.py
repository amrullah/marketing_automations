"""The two public price lists: LiteLLM supplies prices, models.dev is compared with it (ADR 0011 #4).

Requests carry nothing about the owner or clients. The parsing functions are pure and tolerate bad entries,
because both lists are maintained by volunteers.
"""

import math
from typing import Protocol

import httpx

from ..costs.pricing import PRICE_FIELDS
from .names import has_date_suffix

LITELLM_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
MODELSDEV_URL = "https://models.dev/api.json"

_LITELLM_FIELDS = {
    "input": "input_cost_per_token", "output": "output_cost_per_token",
    "cache_write_5m": "cache_creation_input_token_cost",
    "cache_write_1h": "cache_creation_input_token_cost_above_1hr", "cache_read": "cache_read_input_token_cost",
}
_MODELSDEV_FIELDS = {"input": "input", "output": "output", "cache_write_5m": "cache_write", "cache_read": "cache_read"}
OFF_PEAK_REASON = "models.dev shows this provider's off-peak rate. The higher rate is used, so costs are never understated."


class ListUnavailable(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(f"The {name} price list could not be reached. Nothing was changed. Try again later.")


class PriceLists(Protocol):
    def litellm(self) -> dict: ...
    def modelsdev(self) -> dict: ...


class PublicPriceLists:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport  # tests replace the network here

    def _get(self, url: str, name: str) -> dict:
        try:
            with httpx.Client(transport=self._transport, timeout=30, follow_redirects=True) as client:
                data = client.get(url).raise_for_status().json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ListUnavailable(name) from exc
        if not isinstance(data, dict):
            raise ListUnavailable(name)
        return data

    def litellm(self) -> dict:
        return self._get(LITELLM_URL, "LiteLLM")

    def modelsdev(self) -> dict:
        return self._get(MODELSDEV_URL, "models.dev")


def _number(value) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    return float(value) if ok else None


def _per_million(value) -> float | None:
    n = _number(value)
    return None if n is None else round(n * 1e6, 6)


def litellm_models(raw: dict, provider_id: str) -> dict[str, dict]:
    """This provider's entries by API name. Some are listed twice, with and without a `provider/` prefix."""
    plain, prefixed = {}, {}
    for key, entry in raw.items():
        if isinstance(entry, dict) and entry.get("litellm_provider") == provider_id:
            name = key.removeprefix(f"{provider_id}/")
            (plain if name == key else prefixed)[name] = entry
    return {**prefixed, **plain}


def litellm_price(entry: dict) -> dict[str, float] | None:
    """Our five values per million tokens, or None when input or output is not listed."""
    price = {field: _per_million(entry.get(key)) for field, key in _LITELLM_FIELDS.items()}
    if price["input"] is None or price["output"] is None:
        return None
    if price["cache_read"] is None:  # no discount listed: cached input is billed as normal input
        price["cache_read"] = price["input"]
    return {f: price[f] or 0.0 for f in PRICE_FIELDS}


def is_peak_rate(entry: dict) -> bool:
    return bool(entry.get("off_peak_pricing"))


def source_url(entry: dict) -> str | None:
    url = entry.get("source")
    return url if isinstance(url, str) and url.startswith("https://") else None


def modelsdev_model(raw: dict, provider_id: str, name: str) -> dict | None:
    provider = raw.get(provider_id)
    models = provider.get("models") if isinstance(provider, dict) else None
    entry = models.get(name) if isinstance(models, dict) else None
    return entry if isinstance(entry, dict) else None


def _modelsdev_price(entry: dict) -> dict[str, float]:
    cost = entry.get("cost")
    if not isinstance(cost, dict):
        return {}
    found = {f: _number(cost.get(key)) for f, key in _MODELSDEV_FIELDS.items()}
    return {f: v for f, v in found.items() if v is not None}


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)


def same_price(a: dict, b: dict) -> bool:
    return all(_same(a[f], b[f]) for f in PRICE_FIELDS)


def disagreement(entry: dict, other: dict | None) -> dict | None:
    """The fields where models.dev has another price, and why if that is known."""
    price = litellm_price(entry)
    if other is None or price is None:
        return None
    theirs = _modelsdev_price(other)
    fields = [{"field": f, "litellm": price[f], "modelsdev": v} for f, v in theirs.items() if not _same(price[f], v)]
    if not fields:
        return None
    off_peak = entry.get("off_peak_pricing")
    explained = isinstance(off_peak, dict) and all(
        (rate := _per_million(off_peak.get(_LITELLM_FIELDS[d["field"]]))) is not None and _same(rate, d["modelsdev"])
        for d in fields)
    return {"fields": fields, "reason": OFF_PEAK_REASON if explained else None}


def suggestable(litellm: dict, modelsdev: dict, provider_id: str) -> set[str]:
    """Undated text models that are in both lists (ADR 0011 #9)."""
    out = set()
    for name, entry in litellm_models(litellm, provider_id).items():
        other = modelsdev_model(modelsdev, provider_id, name)
        if entry.get("mode") != "chat" or other is None or has_date_suffix(name):
            continue
        modalities = other.get("modalities")
        if isinstance(modalities, dict) and modalities.get("output") == ["text"]:
            out.add(name)
    return out


def effort_levels(other: dict | None) -> list[str]:
    for option in (other or {}).get("reasoning_options") or []:
        if isinstance(option, dict) and option.get("type") == "effort":
            return [v for v in option.get("values") or [] if isinstance(v, str)]
    return []
