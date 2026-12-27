"""Settings: the model and effort of each AI feature (ADR 0011 #7, #10)."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..ai.features import FEATURE_LABELS, FeatureSettings, FeatureSettingsError


class Choice(BaseModel):
    model: str
    effort: str | None = None


def build_ai_features_router(features: FeatureSettings) -> APIRouter:
    r = APIRouter(prefix="/api/settings")

    def _out() -> dict:
        return {"features": features.current(), "options": features.options(), "labels": FEATURE_LABELS}

    @r.get("/ai-features")
    def get() -> dict:
        return _out()

    @r.put("/ai-features")
    def put(body: dict[str, Choice]) -> dict:
        try:
            features.save({k: v.model_dump() for k, v in body.items()})
        except FeatureSettingsError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return _out()

    return r
