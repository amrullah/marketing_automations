"""Which model and effort each feature uses until the owner first saves them on Settings (ADR 0011 #7).

Never hard-coded at call sites (ADR 0002 #9). `ai.features` puts the saved choices on top of these.
"""

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FeatureModel:
    model: str
    effort: str | None  # None: the model has no effort setting
    fallback: str | None  # refusal fallback model; must also have a price
    # What the model can do. The defaults fit Claude, for callers that work without the catalogue.
    provider_id: str = "anthropic"
    image_input: bool = True
    strict_output: bool = True
    max_output_tokens: int | None = None
    accepted_names: tuple[str, ...] = ()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _default_features() -> dict[str, FeatureModel]:
    opus, sonnet = _env("MA_MODEL_OPUS", "claude-opus-5-5"), _env("MA_MODEL_SONNET", "claude-sonnet-5-5")
    opus_fb, sonnet_fb = "claude-opus-4-8", "claude-sonnet-5"  # in the app, the catalogue's fallback applies instead
    return {
        "template_create": FeatureModel(opus, _env("MA_EFFORT_CREATE", "high"), opus_fb),
        "template_suggest": FeatureModel(opus, _env("MA_EFFORT_SUGGEST", "medium"), opus_fb),
        # Needs visual and tone judgement of the rendered creative (ADR 0005 #4).
        "creative_critique": FeatureModel(opus, _env("MA_EFFORT_CRITIQUE", "medium"), opus_fb),
        "template_edit": FeatureModel(sonnet, _env("MA_EFFORT_EDIT", "medium"), sonnet_fb),
        # A narrow vision-classification task, so Sonnet at low effort is enough (ADR 0003 #6).
        "brand_font_suggest": FeatureModel(sonnet, _env("MA_EFFORT_FONT_SUGGEST", "low"), sonnet_fb),
    }


@dataclass(frozen=True)
class AIConfig:
    features: dict[str, FeatureModel] = field(default_factory=_default_features)
    max_tokens: int = 32000
    history_messages: int = 6  # last few chat messages sent with each round

    def for_feature(self, feature: str) -> FeatureModel:
        return self.features[feature]
