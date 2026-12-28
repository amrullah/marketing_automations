"""The model and effort of each AI feature: saved on Settings, checked against the catalogue (ADR 0011 #7, #10)."""

from collections.abc import Callable

from ..catalogue.repository import Model
from ..catalogue.service import Catalogue, key_is_set
from ..storage.app_settings import AppSettingsRepository
from .config import AIConfig, FeatureModel

SETTINGS_KEY = "ai_features"
TEMPLATE_FEATURES = ("template_create", "template_edit", "template_suggest")  # choosable per template (ADR 0012)
FEATURE_LABELS = {
    "template_create": "Create a template", "template_edit": "Edit a template by chat",
    "template_suggest": "Suggest template improvements", "brand_font_suggest": "Suggest a font",
    "creative_critique": "AI critique",
}
NEEDS_IMAGES = {"template_suggest", "creative_critique", "brand_font_suggest"}  # these always send an image


class FeatureSettingsError(Exception):
    """A choice that cannot be saved. The text can be shown as it is."""


class FeatureSettings:
    """Stands in for AIConfig in the app: read for each call, so a saved choice applies to the next one."""

    def __init__(self, catalogue: Catalogue, app_settings: AppSettingsRepository, defaults: AIConfig | None = None) -> None:
        self.catalogue, self._store, self._defaults = catalogue, app_settings, defaults or AIConfig()
        self.max_tokens, self.history_messages = self._defaults.max_tokens, self._defaults.history_messages

    def current(self) -> dict[str, dict]:
        stored = self._store.get(SETTINGS_KEY) or {}
        out = {}
        for feature in FEATURE_LABELS:
            fm = self._defaults.for_feature(feature)
            out[feature] = stored.get(feature) or {"model": fm.model, "effort": fm.effort}
        return out

    def for_feature(self, feature: str) -> FeatureModel:
        return self.for_choice(self.current()[feature])

    def for_choice(self, choice: dict) -> FeatureModel:
        m = self.catalogue.repo.model(choice["model"])
        if m is None:  # an environment variable names a model that was never added; the missing price stops the call
            return FeatureModel(choice["model"], choice["effort"], None)
        return FeatureModel(m.id, choice["effort"], m.fallback_model_id, m.provider_id, m.image_input, m.strict_output,
                            m.max_output_tokens, tuple(m.accepted_names))

    def used_by(self, model_id: str) -> list[str]:
        """Names of the features that use a model, directly or as the fallback of their model."""
        out = []
        for feature, label in FEATURE_LABELS.items():
            fm = self.for_feature(feature)
            if fm.model == model_id:
                out.append(label)
            elif fm.fallback == model_id:
                out.append(f"{label} (as fallback)")
        return out

    def _blocked(self, feature: str, m: Model) -> str | None:
        provider = self.catalogue.provider(m.provider_id)
        if not key_is_set(provider):
            return f"No key for {provider.label}: add {provider.api_key_env} to the .env file and restart the tool."
        if feature in NEEDS_IMAGES and not m.image_input:
            return "It cannot read images, which this feature needs."
        return None

    def _offered(self) -> list[Model]:
        on = {p.id for p in self.catalogue.repo.providers() if p.enabled}
        return [m for m in self.catalogue.repo.models() if m.enabled and m.provider_id in on]

    def options(self) -> dict[str, list[dict]]:
        models = self._offered()
        return {f: [{"model": m.id, "label": m.label, "effort_levels": m.effort_levels, "blocked": self._blocked(f, m)}
                    for m in models] for f in FEATURE_LABELS}

    def problem(self, feature: str, choice: dict, offered: dict[str, Model] | None = None) -> str | None:
        """Why this model and effort cannot be used for the feature, as a sentence; None when they can."""
        offered = offered if offered is not None else {m.id: m for m in self._offered()}
        m = offered.get(choice["model"])
        if m is None:
            known = self.catalogue.repo.model(choice["model"])
            return f"The model '{known.label if known else choice['model']}' is switched off or does not exist."
        if (reason := self._blocked(feature, m)) is not None:
            return f"{m.label} cannot be used. {reason}"
        if not self.catalogue.has(m.id):
            return f"{m.label} has no approved price."
        if choice["effort"] not in (m.effort_levels or [None]):
            return f"Choose an effort level that {m.label} supports."
        return None

    def any_usable(self, configured: Callable[[str], bool]) -> bool:
        return any(configured(m.provider_id) for m in self._offered())

    def template_options(self) -> dict[str, dict]:
        """What the Template Builder offers per action: every switched-on model, blocked ones with the reason."""
        offered, prices, current = self._offered(), self.catalogue.repo.current_prices(), self.current()
        names = {p.id: p.label for p in self.catalogue.repo.providers()}

        def option(feature: str, m: Model) -> dict:
            price = prices.get(m.id)
            blocked = self._blocked(feature, m) or (None if price else "It has no approved price.")
            with_image = blocked or (None if m.image_input else "It cannot read images, which a reference image needs.")
            return {"model": m.id, "label": m.label, "provider": names[m.provider_id], "effort_levels": m.effort_levels,
                    "price": price and {"input": price.prices["input"], "output": price.prices["output"],
                                        "up_to": price.peak_rate},
                    "blocked": blocked, "blocked_with_image": with_image}

        return {f: {"default": current[f], "models": [option(f, m) for m in offered]} for f in TEMPLATE_FEATURES}

    def save(self, choices: dict[str, dict]) -> None:
        if set(choices) != set(FEATURE_LABELS):
            raise FeatureSettingsError("Choose a model for each of the five AI features.")
        offered = {m.id: m for m in self._offered()}
        problems = []
        for feature, choice in choices.items():
            if (problem := self.problem(feature, choice, offered)) is not None:
                problems.append(f"{FEATURE_LABELS[feature]}: {problem}")
        if problems:
            raise FeatureSettingsError("\n".join(problems))
        self._store.set(SETTINGS_KEY, choices)
