"""Curated font catalog and font resolution (ADR 0002 #3). Fonts load from local files only."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
ROLES = ("heading", "body")


@dataclass(frozen=True)
class CuratedFont:
    id: str
    family: str
    category: str
    weights: tuple[int, ...]
    fallback: str

    def closest_weight(self, wanted: int) -> int:
        return min(self.weights, key=lambda w: abs(w - wanted))

    def file(self, weight: int) -> Path:
        return FONTS_DIR / f"{self.id}-{self.closest_weight(weight)}.woff2"


@lru_cache(maxsize=1)
def catalog() -> dict[str, CuratedFont]:
    raw = json.loads((FONTS_DIR / "catalog.json").read_text(encoding="utf-8"))
    return {
        e["id"]: CuratedFont(e["id"], e["family"], e["category"], tuple(e["weights"]), e["fallback"])
        for e in raw
    }


def get(font_id: str) -> CuratedFont:
    try:
        return catalog()[font_id]
    except KeyError:
        raise KeyError(f"'{font_id}' is not in the curated font list") from None


def resolve_font_id(template_default: str, locked: bool, brand_font: str | None) -> str:
    """Locked slot: template's font. Otherwise brand's font for the role if it has one, else template's."""
    if locked or not brand_font:
        return template_default
    return brand_font
