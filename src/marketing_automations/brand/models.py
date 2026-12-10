import re

from pydantic import BaseModel, Field, field_validator

from ..builder.colors import DERIVED_ROLES

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _hex(v: str) -> str:
    if not _HEX.match(v):
        raise ValueError(f"'{v}' is not a #RRGGBB hex colour")
    return v


class BrandColors(BaseModel):
    """5 core roles; any derived role (on_primary, surface, ...) may be overridden (ADR 0002 #4)."""

    primary: str
    secondary: str
    accent: str
    background: str
    text: str
    overrides: dict[str, str] = Field(default_factory=dict)

    @field_validator("primary", "secondary", "accent", "background", "text")
    @classmethod
    def _hex_only(cls, v: str) -> str:
        return _hex(v)

    @field_validator("overrides")
    @classmethod
    def _overrides_ok(cls, v: dict[str, str]) -> dict[str, str]:
        for role, value in v.items():
            if role not in DERIVED_ROLES:
                raise ValueError(f"Only derived roles can be overridden, not '{role}'")
            _hex(value)
        return v

    def core(self) -> dict[str, str]:
        return {r: getattr(self, r) for r in ("primary", "secondary", "accent", "background", "text")}


class BrandFont(BaseModel):
    """A brand font for one role: a curated family id, or an uploaded font file. Neither = template default."""

    font_id: str | None = None  # curated family id
    family: str = ""  # for an uploaded file
    file: str | None = None  # path relative to the client's fonts/ folder
    weight: int = 400
    fallback: str = "sans-serif"


class BrandFonts(BaseModel):
    heading: BrandFont | None = None
    body: BrandFont | None = None


class Brand(BaseModel):
    name: str
    colors: BrandColors
    fonts: BrandFonts = Field(default_factory=BrandFonts)
    # Path relative to the client's assets/ folder.
    logo: str
