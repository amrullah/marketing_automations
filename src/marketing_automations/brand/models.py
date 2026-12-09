import re

from pydantic import BaseModel, field_validator

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class BrandColors(BaseModel):
    background: str
    surface: str
    text: str
    muted_text: str
    accent: str
    cta_background: str
    cta_text: str

    @field_validator("*")
    @classmethod
    def _hex_only(cls, v: str) -> str:
        if not _HEX.match(v):
            raise ValueError(f"'{v}' is not a #RRGGBB hex colour")
        return v


class BrandFont(BaseModel):
    family: str
    # Path relative to the client's fonts/ folder. None = use the fallback stack only.
    file: str | None = None
    weight: int = 400
    fallback: str = "sans-serif"


class BrandFonts(BaseModel):
    heading: BrandFont
    body: BrandFont


class Brand(BaseModel):
    name: str
    colors: BrandColors
    fonts: BrandFonts
    # Path relative to the client's assets/ folder.
    logo: str
