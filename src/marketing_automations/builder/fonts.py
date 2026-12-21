"""Moved to design/fonts.py; re-exported so existing imports keep working."""

from ..design.fonts import (
    CuratedFont,
    FONTS_DIR,
    ROLES,
    catalog,
    get,
    resolve_font_id,
)

__all__ = [
    "CuratedFont",
    "FONTS_DIR",
    "ROLES",
    "catalog",
    "get",
    "resolve_font_id",
]
