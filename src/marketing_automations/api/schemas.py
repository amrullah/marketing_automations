from pydantic import BaseModel


class VariationOut(BaseModel):
    index: int
    values: dict[str, str]
    status: str
    issues: list[str]
    image_url: str | None


class RunOut(BaseModel):
    id: str
    brand: str
    template_id: str
    revision_id: str
    brand_revision_id: str | None = None
    creative_revision_id: str | None = None
    status: str
    created_at: str
    product_image_url: str | None
    variations: list[VariationOut]


class FieldOut(BaseModel):
    key: str
    label: str
    kind: str
    required: bool
    max_chars: int


class TemplateOut(BaseModel):
    id: str
    name: str
    style: str
    product_image_mode: str
    fields: list[FieldOut]
    kind: str = "base"  # base | copy (ADR 0008)
    brand_id: str | None = None
    brand_name: str | None = None
    base_name: str | None = None
    base_changed: bool = False
    base_retired: bool = False
