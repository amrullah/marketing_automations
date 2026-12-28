"""Template revision parts: settings (controls), manifest (tool-owned description)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import fonts
from .fields import CATALOG, TEXT_FIELDS

CANVAS_SIZE = (1080, 1350)
ProductMode = Literal["cutout", "photo"]
Tone = Literal["follow", "light", "dark"]

# Nudge from the designed position, as a percentage of the image's own size.
POSITION_PRESETS: dict[str, tuple[int, int]] = {
    "center": (0, 0), "left": (-20, 0), "right": (20, 0), "up": (0, -15), "down": (0, 15),
    "up_left": (-20, -15), "up_right": (20, -15), "down_left": (-20, 15), "down_right": (20, 15),
}
LOGO_CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")


class SlotSettings(BaseModel):
    font_role: Literal["heading", "body"] = "body"
    font_locked: bool = False
    locked_font_id: str | None = None  # used only when font_locked
    max_size: int = Field(default=48, ge=8, le=400)
    min_size: int = Field(default=20, ge=6, le=400)
    weight: Literal[400, 700] = 400
    align: Literal["left", "center", "right"] = "left"
    letter_spacing: float = Field(default=0.0, ge=-0.1, le=0.5)  # em
    line_height: float = Field(default=1.2, ge=0.8, le=2.5)
    text_case: Literal["none", "upper", "lower", "capitalize"] = "none"
    fit: Literal["shrink", "fixed"] = "shrink"  # "fixed": one font size, text never shrinks (ADR 0006 #3)

    @model_validator(mode="after")
    def _check(self) -> "SlotSettings":
        if self.fit == "fixed" and self.min_size != self.max_size:
            raise ValueError("a fixed-size slot needs min_size == max_size")
        if self.min_size > self.max_size:
            raise ValueError("min_size must not exceed max_size")
        if self.font_locked and self.locked_font_id:
            fonts.get(self.locked_font_id)
        return self


class ProductImageSettings(BaseModel):
    position: Literal[tuple(POSITION_PRESETS)] = "center"  # type: ignore[valid-type]
    offset_x: int = Field(default=0, ge=-1080, le=1080)
    offset_y: int = Field(default=0, ge=-1350, le=1350)
    scale: float = Field(default=1.0, ge=0.3, le=2.0)


class LogoSettings(BaseModel):
    corner: Literal[LOGO_CORNERS] = "top_left"  # type: ignore[valid-type]
    height: int = Field(default=56, ge=16, le=200)
    margin: int = Field(default=48, ge=0, le=200)
    offset_x: int = Field(default=0, ge=-1080, le=1080)
    offset_y: int = Field(default=0, ge=-1350, le=1350)


class ElementLayout(BaseModel):
    """Where the owner put a text element: an offset from the template's own place, and an optional box."""
    dx: int = Field(default=0, ge=-2160, le=2160)
    dy: int = Field(default=0, ge=-2700, le=2700)
    w: int | None = Field(default=None, ge=1, le=2160)
    h: int | None = Field(default=None, ge=1, le=2700)


class TemplateSettings(BaseModel):
    tone: Tone = "follow"  # a fixed tone swaps the brand's background and text when needed (ADR 0013 #4)
    default_fonts: dict[Literal["heading", "body"], str] = Field(
        default_factory=lambda: {"heading": "playfair-display", "body": "inter"}
    )
    slots: dict[str, SlotSettings] = Field(default_factory=dict)
    product_image: ProductImageSettings = Field(default_factory=ProductImageSettings)
    logo: LogoSettings = Field(default_factory=LogoSettings)
    layout: dict[str, ElementLayout] = Field(default_factory=dict)  # text slot -> offset and box
    hidden: list[str] = Field(default_factory=list)  # names of data-optional elements that are hidden

    @model_validator(mode="after")
    def _check(self) -> "TemplateSettings":
        for role, fid in self.default_fonts.items():
            fonts.get(fid)
        for key in self.slots:
            if key not in TEXT_FIELDS:
                raise ValueError(f"'{key}' is not a text field")
        for key in self.layout:
            if key not in TEXT_FIELDS:
                raise ValueError(f"layout: '{key}' is not a text field")
        return self

    def slot(self, key: str) -> SlotSettings:
        return self.slots.get(key) or SlotSettings()


class FieldSpec(BaseModel):
    key: str
    required: bool = True
    max_chars: int = 0

    @model_validator(mode="after")
    def _check(self) -> "FieldSpec":
        if self.key not in CATALOG:
            raise ValueError(f"'{self.key}' is not in the field catalog")
        f = CATALOG[self.key]
        if f.kind == "text" and not 1 <= self.max_chars <= f.max_chars:
            raise ValueError(f"max_chars for '{self.key}' must be between 1 and {f.max_chars}")
        return self


class Manifest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    style: str
    fields: list[FieldSpec]
    product_image_mode: ProductMode = "cutout"

    def field(self, key: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.key == key), None)
