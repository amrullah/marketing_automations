"""Brand kit values (ADR 0002 #3/#4, ADR 0003 #4/#5): 5 core colours + derived overrides, curated fonts."""

import re

from pydantic import BaseModel, Field, field_validator

from ..builder import fonts as font_catalog
from ..builder.colors import CORE_ROLES, DERIVED_ROLES

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
FONT_ROLES = ("heading", "body")


def _hex(v: str) -> str:
    if not isinstance(v, str) or not _HEX.match(v):
        raise ValueError(f"'{v}' is not a #RRGGBB hex colour")
    return v.upper()


class BrandColors(BaseModel):
    """5 core roles; any derived role (on_primary, surface, ...) may be overridden (ADR 0002 #4)."""

    primary: str
    secondary: str
    accent: str
    background: str
    text: str
    overrides: dict[str, str] = Field(default_factory=dict)

    @field_validator(*CORE_ROLES)
    @classmethod
    def _hex_only(cls, v: str) -> str:
        return _hex(v)

    @field_validator("overrides")
    @classmethod
    def _overrides_ok(cls, v: dict[str, str]) -> dict[str, str]:
        out = {}
        for role, value in v.items():
            if role not in DERIVED_ROLES:
                raise ValueError(f"Only derived roles can be overridden, not '{role}'")
            out[role] = _hex(value)
        return out

    def core(self) -> dict[str, str]:
        return {r: getattr(self, r) for r in CORE_ROLES}


class BrandFonts(BaseModel):
    """A curated font id per role. None = the template's default font (ADR 0003 #5)."""

    heading: str | None = None
    body: str | None = None

    @field_validator("heading", "body", mode="before")
    @classmethod
    def _curated_only(cls, v):
        if isinstance(v, dict):  # the old {"font_id": ...} shape; font files are no longer supported
            if v.get("file") or v.get("family"):
                raise ValueError("Brand font files are not supported; pick a font from the curated list")
            v = v.get("font_id")
        if v in (None, ""):
            return None
        if not isinstance(v, str):
            raise ValueError("A font must be a curated font id")
        try:
            font_catalog.get(v)
        except KeyError as exc:  # pydantic only turns ValueError into a validation error
            raise ValueError(exc.args[0]) from None
        return v


class BrandFile(BaseModel):
    """brand.json in a seed folder or an export zip."""

    format: int = 1
    name: str = Field(min_length=1, max_length=80)
    colors: BrandColors
    fonts: dict = Field(default_factory=dict)
    logo: str | None = None  # seed folders only: logo file name next to brand.json
