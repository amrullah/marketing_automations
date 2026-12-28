"""Colour roles (ADR 0002 #4): 5 core roles stored per brand, derived roles calculated by the tool."""

import re
from dataclasses import dataclass, field

CORE_ROLES = ("primary", "secondary", "accent", "background", "text")
DERIVED_ROLES = ("on_primary", "on_secondary", "on_accent", "surface", "muted_text")
ALL_ROLES = CORE_ROLES + DERIVED_ROLES

SURFACE_MIX = 0.08  # background mixed this far towards text
MUTED_MIX = 0.35  # text mixed this far towards background

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def parse_hex(value: str) -> tuple[int, int, int]:
    if not _HEX.match(value):
        raise ValueError(f"'{value}' is not a #RRGGBB hex colour")
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def to_hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = (max(0, min(255, round(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def mix(a: str, b: str, t: float) -> str:
    """`a` moved fraction `t` of the way towards `b`."""
    ra, rb = parse_hex(a), parse_hex(b)
    return to_hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def _lin(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def luminance(value: str) -> float:
    r, g, b = (_lin(c) for c in parse_hex(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def required_ratio(font_px: float) -> float:
    """WCAG: 3:1 for text of 24px and up, otherwise 4.5:1."""
    return 3.0 if font_px >= 24 else 4.5


def best_on(bg: str, candidates: list[str]) -> str:
    # Ties go to the earlier candidate, so the preference order (text, background, black, white) holds.
    return max(candidates, key=lambda c: (round(contrast_ratio(bg, c), 6), -candidates.index(c)))


@dataclass(frozen=True)
class ColorSet:
    """Resolved colours for every role."""

    colors: dict[str, str] = field(default_factory=dict)

    def css_vars(self) -> str:
        return "".join(f"--color-{r.replace('_', '-')}: {self.colors[r]};" for r in ALL_ROLES)

    def with_tone(self, tone: str) -> "ColorSet":
        """The same brand on a "dark" or "light" background (ADR 0013 #4). "follow" keeps the brand's own.

        Swaps background and text when the brand has the opposite tone. What is derived from those two is worked out
        again, also where the brand overrides it: its value was chosen for the other background.
        """
        background, text = self.colors["background"], self.colors["text"]
        is_dark = luminance(background) < luminance(text)
        if tone == "follow" or is_dark == (tone == "dark"):
            return self
        return ColorSet({**self.colors, "background": text, "text": background, **_supporting(text, background)})


def _supporting(background: str, text: str) -> dict[str, str]:
    return {"surface": mix(background, text, SURFACE_MIX), "muted_text": mix(text, background, MUTED_MIX)}


def resolve(core: dict[str, str], overrides: dict[str, str] | None = None) -> ColorSet:
    """Derive the supporting roles from the core ones, then apply any brand overrides."""
    missing = [r for r in CORE_ROLES if r not in core]
    if missing:
        raise ValueError(f"Missing core colour roles: {', '.join(missing)}")
    overrides = overrides or {}
    unknown = [r for r in overrides if r not in DERIVED_ROLES]
    if unknown:
        raise ValueError(f"Only derived roles can be overridden, got: {', '.join(unknown)}")
    for v in list(core.values()) + list(overrides.values()):
        parse_hex(v)

    out = dict(core)
    candidates = [core["text"], core["background"], "#000000", "#FFFFFF"]
    out["on_primary"] = best_on(core["primary"], candidates)
    out["on_secondary"] = best_on(core["secondary"], candidates)
    out["on_accent"] = best_on(core["accent"], candidates)
    out.update(_supporting(core["background"], core["text"]))
    out.update(overrides)
    return ColorSet({r: out[r].upper() for r in ALL_ROLES})


# Preset palettes, core roles only, so derivation is exercised too.
PRESET_PALETTES: dict[str, dict[str, str]] = {
    "light": {"primary": "#1F3A5F", "secondary": "#E4ECF5", "accent": "#E4572E", "background": "#FFFFFF", "text": "#1B1B1F"},
    "dark": {"primary": "#F2C14E", "secondary": "#2A2D3A", "accent": "#4ECDC4", "background": "#12131A", "text": "#F5F5F7"},
    "saturated": {"primary": "#D7263D", "secondary": "#1B9AAA", "accent": "#FFC914", "background": "#FFF4E0", "text": "#1A1A1A"},
    "pastel": {"primary": "#7A6C9D", "secondary": "#BFD8D2", "accent": "#F4A6B7", "background": "#FBF3EE", "text": "#3D3A4B"},
    "monochrome": {"primary": "#222222", "secondary": "#DDDDDD", "accent": "#666666", "background": "#F7F7F7", "text": "#111111"},
}


def preset(name: str) -> ColorSet:
    return resolve(PRESET_PALETTES[name])
