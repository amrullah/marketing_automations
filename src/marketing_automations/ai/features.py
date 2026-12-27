"""The model and effort of each AI feature: saved on Settings, checked against the catalogue (ADR 0011 #7, #10)."""

from ..catalogue.repository import Model
from ..catalogue.service import Catalogue, key_is_set
from ..storage.app_settings import AppSettingsRepository
from .config import AIConfig, FeatureModel

SETTINGS_KEY = "ai_features"
UNLOCKED_FORMATS = ("anthropic",)  # the API formats features may use; task 2 adds "openai" (ADR 0011 #10)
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
        choice = self.current()[feature]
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
        if provider.api_format not in UNLOCKED_FORMATS:
            return f"{provider.label} models can be used for AI features in a later version."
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

    def save(self, choices: dict[str, dict]) -> None:
        if set(choices) != set(FEATURE_LABELS):
            raise FeatureSettingsError("Choose a model for each of the five AI features.")
        offered = {m.id: m for m in self._offered()}
        problems = []
        for feature, choice in choices.items():
            label, m = FEATURE_LABELS[feature], offered.get(choice["model"])
            if m is None:
                problems.append(f"{label}: the model '{choice['model']}' is switched off or does not exist.")
            elif (reason := self._blocked(feature, m)) is not None:
                problems.append(f"{label}: {m.label} cannot be used. {reason}")
            elif not self.catalogue.has(m.id):
                problems.append(f"{label}: {m.label} has no approved price.")
            elif choice["effort"] not in (m.effort_levels or [None]):
                problems.append(f"{label}: choose an effort level that {m.label} supports.")
        if problems:
            raise FeatureSettingsError("\n".join(problems))
        self._store.set(SETTINGS_KEY, choices)
