"""Moved to design/fields.py; re-exported so existing imports keep working."""

from ..design.fields import (
    CATALOG,
    FieldDef,
    SLOT_NAMES,
    STYLES,
    TEXT_FIELDS,
    clamp_max_chars,
    sample_text,
    star_glyphs,
)

__all__ = [
    "CATALOG",
    "FieldDef",
    "SLOT_NAMES",
    "STYLES",
    "TEXT_FIELDS",
    "clamp_max_chars",
    "sample_text",
    "star_glyphs",
]
