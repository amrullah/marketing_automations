"""Models and prices HTTP API (ADR 0011). Thin: all rules live in catalogue.service."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictBool, StrictInt

from ..catalogue.price_lists import ListUnavailable
from ..catalogue.repository import ApprovedPrice, Model, Provider
from ..catalogue.service import Catalogue, CatalogueConflict, CatalogueError, NotInCatalogue, key_is_set


class ProviderIn(BaseModel):
    label: str
    api_format: str
    base_url: str | None = None
    api_key_env: str
    enabled: StrictBool = True


class NewProviderIn(ProviderIn):
    id: str


class PricesIn(BaseModel):
    """USD per million tokens."""
    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


class PriceIn(BaseModel):
    prices: PricesIn
    peak_rate: StrictBool
    source: Literal["litellm", "manual"]
    source_url: str | None = None


class ApprovalIn(PriceIn):
    model_id: str


class ModelIn(BaseModel):
    provider_id: str
    label: str = ""
    image_input: StrictBool
    strict_output: StrictBool
    effort_levels: list[str]
    max_output_tokens: StrictInt
    fallback_model_id: str | None = None
    accepted_names: list[str] = []
    enabled: StrictBool = True


class NewModelIn(ModelIn):
    id: str
    price: PriceIn


class DismissIn(BaseModel):
    provider_id: str
    name: str


def build_catalogue_router(catalogue: Catalogue) -> APIRouter:
    r = APIRouter(prefix="/api/ai")

    def guarded(fn):
        try:
            return fn()
        except NotInCatalogue as exc:
            raise HTTPException(404, detail=str(exc)) from exc
        except CatalogueConflict as exc:
            raise HTTPException(409, detail=str(exc)) from exc
        except CatalogueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except ListUnavailable as exc:
            raise HTTPException(502, detail=str(exc)) from exc

    def _provider(p: Provider) -> dict:
        return {**asdict(p), "key_set": key_is_set(p)}

    def _price(p: ApprovedPrice | None) -> dict | None:
        return None if p is None else asdict(p)

    def _model(m: Model, price: ApprovedPrice | None) -> dict:
        return {**asdict(m), "price": _price(price), "used_by": catalogue.used_by(m.id)}

    def _one(m: Model) -> dict:
        return _model(m, catalogue.repo.current_price(m.id))

    @r.get("/catalogue")
    def overview() -> dict:
        prices = catalogue.repo.current_prices()
        return {"providers": [_provider(p) for p in catalogue.repo.providers()],
                "models": [_model(m, prices.get(m.id)) for m in catalogue.repo.models()],
                "last_checked_at": catalogue.last_checked_at(), "suggestions": catalogue.suggestions()}

    @r.post("/providers", status_code=201)
    def add_provider(body: NewProviderIn) -> dict:
        return guarded(lambda: _provider(catalogue.add_provider(body.model_dump())))

    @r.put("/providers/{pid}")
    def update_provider(pid: str, body: ProviderIn) -> dict:
        return guarded(lambda: _provider(catalogue.update_provider(pid, body.model_dump())))

    @r.get("/models/lookup")
    def lookup(provider: str, name: str) -> dict:
        return guarded(lambda: catalogue.lookup(provider, name))

    @r.post("/models", status_code=201)
    def add_model(body: NewModelIn) -> dict:
        return guarded(lambda: _one(catalogue.add_model(body.model_dump(exclude={"price"}), body.price.model_dump())))

    @r.put("/models/{mid:path}")
    def update_model(mid: str, body: ModelIn) -> dict:
        return guarded(lambda: _one(catalogue.update_model(mid, body.model_dump())))

    @r.post("/prices/check")
    def check() -> dict:
        return guarded(catalogue.check)

    @r.post("/prices")
    def approve(body: list[ApprovalIn]) -> dict:
        def run():
            catalogue.approve([i.model_dump() for i in body])
            return {k: _price(v) for k, v in catalogue.repo.current_prices().items()}
        return guarded(run)

    @r.get("/prices")
    def history(model_id: str) -> list[dict]:
        """Newest first; the first one is the current price."""
        return guarded(lambda: [_price(p) for p in catalogue.repo.price_history(catalogue.model(model_id).id)])

    @r.post("/suggestions/dismiss")
    def dismiss(body: DismissIn) -> list[dict]:
        return guarded(lambda: catalogue.dismiss(body.provider_id, body.name))

    return r
