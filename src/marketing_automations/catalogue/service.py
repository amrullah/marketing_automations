"""The model catalogue: which providers and models exist, what they can do and what they cost (ADR 0011).

It is the app's price source: every AI call reads the current approved price here, so an approval applies at once.
"""

import logging
import math
import os
import re
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path
from urllib.parse import urlsplit

from ..costs.pricing import PRICE_FIELDS, MissingPrice, ModelPrice, PriceList
from ..storage.app_settings import AppSettingsRepository
from ..storage.database import Database
from . import price_lists as lists
from .names import RESPONSES_REASON, needs_responses_api
from .repository import ApprovedPrice, CatalogueRepository, Model, Provider, now

log = logging.getLogger(__name__)

API_FORMATS = ("anthropic", "openai")
EFFORT_ORDER = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
CHECK_KEY = "price_check"
DEFAULT_MAX_OUTPUT = 32000

_CLAUDE_EFFORTS = ["low", "medium", "high", "xhigh", "max"]
SEED_PROVIDERS = (
    Provider("anthropic", "Claude (Anthropic)", "anthropic", None, "ANTHROPIC_API_KEY", True, None),
    Provider("deepseek", "DeepSeek", "openai", "https://api.deepseek.com", "DEEPSEEK_API_KEY", True, None),
    Provider("openai", "OpenAI", "openai", "https://api.openai.com/v1", "OPENAI_API_KEY", True, None),
)
SEED_MODELS = tuple(  # a fallback must exist before the model that names it
    Model(mid, "anthropic", label, True, True, _CLAUDE_EFFORTS, 128000, fallback, [], True)
    for mid, label, fallback in (
        ("claude-opus-4-8", "Claude Opus 4.8", None), ("claude-sonnet-5", "Claude Sonnet 5", None),
        ("claude-opus-5-5", "Claude Opus 5.5", "claude-opus-4-8"),
        ("claude-sonnet-5-5", "Claude Sonnet 5.5", "claude-sonnet-5"),
    )
)


class CatalogueError(Exception):
    """An entry the owner must correct. The text can be shown as it is."""


class NotInCatalogue(CatalogueError):
    pass


class CatalogueConflict(CatalogueError):
    """Already there, or still in use."""


def key_is_set(provider: Provider) -> bool:
    if os.environ.get(provider.api_key_env):
        return True
    # The Anthropic SDK also signs in with a token or an `ant auth login` profile.
    return provider.id == "anthropic" and provider.base_url is None and bool(
        os.environ.get("ANTHROPIC_AUTH_TOKEN") or (Path.home() / ".config" / "anthropic").is_dir())


def _https(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and bool(parts.hostname) and "@" not in parts.netloc
                and not parts.query and not parts.fragment and not re.search(r"\s", url))
    except ValueError:
        return False


class Catalogue:
    def __init__(self, db: Database, price_lists: lists.PriceLists,
                 used_by: Callable[[str], list[str]] = lambda model_id: []) -> None:
        self.repo = CatalogueRepository(db)
        self._app_settings = AppSettingsRepository(db)
        self._lists = price_lists
        self.used_by = used_by  # names the AI features using a model; `ai` supplies it, so no import cycle (#7)

    def seed(self, prices_path: Path) -> None:
        """Fill empty tables on first start. After that, prices.toml has no effect (ADR 0011 #1, #2)."""
        if not self.repo.providers():
            for p in SEED_PROVIDERS:
                self.repo.save_provider(p)
        if not self.repo.models():
            for m in SEED_MODELS:
                self.repo.save_model(m)
        if self.repo.has_prices() or not prices_path.is_file():
            return
        known = {m.id for m in self.repo.models()}
        rows = []
        for p in PriceList.load(prices_path).all():
            if p.model in known:
                rows.append(ApprovedPrice(p.model, {f: getattr(p, f) for f in PRICE_FIELDS}, False, "seed", None,
                                          p.effective_from))
            else:
                log.warning("%s has a price for %s, which is not in the catalogue; it was not imported",
                            prices_path.name, p.model)
        self.repo.add_prices(rows)

    # ---- the price source for AI calls
    def require(self, model: str) -> ModelPrice:
        price = self.repo.current_price(model)
        if price is None:
            raise MissingPrice(model)
        return price.as_model_price()

    def has(self, model: str) -> bool:
        return self.repo.current_price(model) is not None

    # ---- reading
    def provider(self, provider_id: str) -> Provider:
        p = self.repo.provider(provider_id)
        if p is None:
            raise NotInCatalogue(f"There is no provider '{provider_id}'.")
        return p

    def model(self, model_id: str) -> Model:
        m = self.repo.model(model_id)
        if m is None:
            raise NotInCatalogue(f"There is no model '{model_id}' on the Models and prices screen.")
        return m

    def last_checked_at(self) -> str | None:
        return (self._app_settings.get(CHECK_KEY) or {}).get("last_checked_at")

    def suggestions(self) -> list[dict]:
        return [{"provider_id": p, "name": n} for p, n in self.repo.suggestions()]

    # ---- providers
    def add_provider(self, data: dict) -> Provider:
        if self.repo.provider(data["id"]) is not None:
            raise CatalogueConflict(f"The provider '{data['id']}' is already there.")
        return self._save_provider(data)

    def update_provider(self, provider_id: str, data: dict) -> Provider:
        old = self.provider(provider_id)
        users = self._provider_users(provider_id)
        if users and not data["enabled"]:
            raise CatalogueConflict(f"{old.label} is used by: {', '.join(users)}. Choose another model for them on the "
                                    "Settings page first.")
        if users and data["api_format"] != old.api_format:
            raise CatalogueConflict(f"{old.label} is used by: {', '.join(users)}, so its connection type cannot change.")
        return self._save_provider({**data, "id": provider_id})

    def _provider_users(self, provider_id: str) -> list[str]:
        names = [n for m in self.repo.models() if m.provider_id == provider_id for n in self.used_by(m.id)]
        return list(dict.fromkeys(names))

    def _save_provider(self, data: dict) -> Provider:
        p = Provider(data["id"].strip(), data["label"].strip() or data["id"], data["api_format"],
                     (data.get("base_url") or "").strip() or None, data["api_key_env"].strip(), data["enabled"], None)
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", p.id):
            raise CatalogueError("The provider's name must be the one the price list uses, in small letters, such as 'openai'.")
        if p.api_format not in API_FORMATS:
            raise CatalogueError("The connection type must be Claude-style or OpenAI-style.")
        if p.base_url is None and p.id != "anthropic":
            raise CatalogueError("Enter the provider's address.")
        if p.base_url is not None and not _https(p.base_url):
            raise CatalogueError("The address must be a secure one that starts with https://, because the key is sent there.")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", p.api_key_env):
            raise CatalogueError("The key name must look like OPENAI_API_KEY: capital letters, numbers and underscores.")
        self.repo.save_provider(p)
        return self.provider(p.id)

    # ---- models
    def add_model(self, data: dict, price: dict) -> Model:
        """A new model with its first approved price."""
        model_id = data["id"].strip()
        existing = self.repo.model(model_id)
        if existing is not None:
            raise CatalogueConflict(f"The model '{model_id}' is already there"
                                    + ("." if existing.enabled else ", switched off. Switch it on instead."))
        m = self._checked_model(data)
        if needs_responses_api(m.provider_id, m.id):
            raise CatalogueError(RESPONSES_REASON)
        self.repo.save_model(m, self._checked_price(m.id, price))
        return m

    def update_model(self, model_id: str, data: dict) -> Model:
        old = self.model(model_id)
        if data["provider_id"] != old.provider_id:
            raise CatalogueError("A model cannot move to another provider.")
        users = self.used_by(model_id)
        if users and not data["enabled"]:
            raise CatalogueConflict(f"{old.label} is used by: {', '.join(users)}. Choose another model for them on the "
                                    "Settings page first.")
        m = self._checked_model({**data, "id": model_id})
        self.repo.save_model(m)
        return m

    def _checked_model(self, data: dict) -> Model:
        provider = self.provider(data["provider_id"])
        model_id = data["id"].strip()
        if not model_id or re.search(r"\s", model_id):
            raise CatalogueError("Enter the model's name exactly as the provider writes it, without spaces.")
        if data["max_output_tokens"] < 1:
            raise CatalogueError("The maximum answer length must be at least 1.")
        unknown = [e for e in data["effort_levels"] if e not in EFFORT_ORDER]
        if unknown:
            raise CatalogueError(f"Unknown effort level: {', '.join(unknown)}. Use: {', '.join(EFFORT_ORDER)}.")
        fallback = data.get("fallback_model_id") or None
        if fallback is not None:
            self._check_fallback(model_id, provider, fallback)
        names = [n.strip() for n in data.get("accepted_names") or [] if n.strip()]
        return Model(model_id, provider.id, data["label"].strip() or model_id, data["image_input"], data["strict_output"],
                     sorted(set(data["effort_levels"]), key=EFFORT_ORDER.index), data["max_output_tokens"], fallback,
                     list(dict.fromkeys(names)), data.get("enabled", True))

    def _check_fallback(self, model_id: str, provider: Provider, fallback: str) -> None:
        if provider.api_format != "anthropic":
            raise CatalogueError("Only Claude-style models can have a fallback model.")
        other = self.repo.model(fallback)
        if fallback == model_id or other is None or other.provider_id != provider.id:
            raise CatalogueError(f"The fallback must be another model from {provider.label}.")
        if not self.has(fallback):
            raise CatalogueError(f"The fallback model '{fallback}' has no approved price yet.")

    # ---- prices
    def approve(self, items: list[dict]) -> None:
        """Save prices exactly as the owner saw them. All of them, or none."""
        self.repo.add_prices([self._checked_price(self.model(i["model_id"]).id, i) for i in items])

    @staticmethod
    def _checked_price(model_id: str, data: dict) -> ApprovedPrice:
        prices = {f: float(data["prices"][f]) for f in PRICE_FIELDS}
        if not all(math.isfinite(v) and v >= 0 for v in prices.values()):
            raise CatalogueError("Every price must be a number of 0 or more.")
        if data["source"] not in ("litellm", "manual"):
            raise CatalogueError("A price comes from the price list or is typed by hand.")
        url = data.get("source_url") or None
        if url is not None and not url.startswith("https://"):
            raise CatalogueError("The source link must start with https://.")
        return ApprovedPrice(model_id, prices, data["peak_rate"], data["source"], url, now())

    def check(self) -> dict:
        """Compare every switched-on model with the lists. Saves the date and new suggestions, never a price."""
        litellm = self._lists.litellm()  # raises ListUnavailable: then nothing is saved
        try:
            modelsdev = self._lists.modelsdev()
        except lists.ListUnavailable:
            log.warning("Price check without a comparison: models.dev could not be reached")
            modelsdev = None
        enabled = [p for p in self.repo.providers() if p.enabled]
        current = self.repo.current_prices()
        changes, not_found, unchanged = [], [], []
        for p in enabled:
            entries = lists.litellm_models(litellm, p.id)
            for m in (m for m in self.repo.models() if m.enabled and m.provider_id == p.id):
                entry = entries.get(m.id)
                new = lists.litellm_price(entry) if entry else None
                who = {"model_id": m.id, "label": m.label}
                if new is None:
                    not_found.append(who)
                    continue
                other = lists.modelsdev_model(modelsdev, p.id, m.id) if modelsdev is not None else None
                gap, peak, old = lists.disagreement(entry, other), lists.is_peak_rate(entry), current.get(m.id)
                if old is not None and lists.same_price(old.prices, new) and old.peak_rate == peak:
                    if gap:
                        unchanged.append({**who, "disagreement": gap})
                    continue
                changes.append({**who, "old": old.prices if old else None, "old_peak_rate": bool(old and old.peak_rate),
                                "new": new, "peak_rate": peak, "source": "litellm",
                                "source_url": lists.source_url(entry), "disagreement": gap})
        if modelsdev is not None:
            for p in enabled:
                self._note_listed(p, lists.suggestable(litellm, modelsdev, p.id))
        checked_at = now()
        self._app_settings.set(CHECK_KEY, {"last_checked_at": checked_at})
        return {"checked_at": checked_at, "compared": modelsdev is not None, "changes": changes, "not_found": not_found,
                "unchanged_disagreements": unchanged, "suggestions": self.suggestions()}

    def _note_listed(self, provider: Provider, names: set[str]) -> None:
        """Remember what is listed. Only names that appeared since this provider's first check are suggested (#9)."""
        first = provider.baseline_at is None
        new = names - set(self.repo.listed(provider.id))
        mine = {m.id for m in self.repo.models()}
        self.repo.add_listed(provider.id, {n: "seen" if first or n in mine else "suggested" for n in new}, baseline=first)

    def dismiss(self, provider_id: str, name: str) -> list[dict]:
        if not self.repo.dismiss(provider_id, name):
            raise NotInCatalogue(f"'{name}' is not a suggested model.")
        return self.suggestions()

    def lookup(self, provider_id: str, name: str) -> dict:
        """Everything the lists know about a model, to fill in the new-model form."""
        provider, name = self.provider(provider_id), name.strip()
        blocked = RESPONSES_REASON if needs_responses_api(provider_id, name) else None
        model = Model(name, provider_id, name, False, False, [], DEFAULT_MAX_OUTPUT, None, [], True)
        out = {"blocked": blocked, "listed": False, "reachable": True, "price": None, "disagreement": None}
        try:
            entry = lists.litellm_models(self._lists.litellm(), provider_id).get(name)
        except lists.ListUnavailable:
            entry, out["reachable"] = None, False
        try:
            other = lists.modelsdev_model(self._lists.modelsdev(), provider_id, name)
        except lists.ListUnavailable:
            other = None
        if other is not None:
            model = replace(model, label=str(other.get("name") or name),
                            effort_levels=[e for e in lists.effort_levels(other) if e in EFFORT_ORDER])
        if entry is not None:
            mode = entry.get("mode")
            if mode == "responses":
                out["blocked"] = RESPONSES_REASON
            elif mode != "chat" and blocked is None:
                out["blocked"] = "This is not a text model, so the AI features cannot use it."
            limit = entry.get("max_output_tokens")
            # The lists say DeepSeek enforces a structure, but only OpenAI and Claude do. Off is always safe (#6).
            strict = bool(entry.get("supports_response_schema")) and provider_id in ("anthropic", "openai")
            model = replace(model, image_input=bool(entry.get("supports_vision")), strict_output=strict,
                            max_output_tokens=limit if isinstance(limit, int) and limit > 0 else DEFAULT_MAX_OUTPUT)
            prices = lists.litellm_price(entry)
            if prices is not None:
                out.update(listed=True, disagreement=lists.disagreement(entry, other), price={
                    "prices": prices, "peak_rate": lists.is_peak_rate(entry), "source": "litellm",
                    "source_url": lists.source_url(entry)})
        return {**out, "model": asdict(model), "provider_label": provider.label}
