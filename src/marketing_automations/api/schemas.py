from pydantic import BaseModel, Field, field_validator


class VariationIn(BaseModel):
    headline: str = Field(max_length=80)
    offer: str = Field(default="", max_length=60)
    cta: str = Field(max_length=24)

    @field_validator("headline", "offer", "cta")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("headline", "cta")
    @classmethod
    def _required(cls, v: str) -> str:
        if not v:
            raise ValueError("must not be empty")
        return v


class VariationOut(BaseModel):
    index: int
    headline: str
    offer: str
    cta: str
    status: str
    issues: list[str]
    image_url: str | None


class RunOut(BaseModel):
    id: str
    client: str
    template: str
    status: str
    created_at: str
    product_image_url: str
    variations: list[VariationOut]
