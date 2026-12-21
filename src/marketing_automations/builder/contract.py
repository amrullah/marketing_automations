"""Moved to design/contract.py; re-exported so existing imports keep working."""

from ..design.contract import (
    BLOCK_AT_RULES,
    COLOR_FUNCTIONS,
    FORBIDDEN_ATTRS,
    FORBIDDEN_AT_RULES,
    FORBIDDEN_FUNCTIONS,
    FORBIDDEN_TAGS,
    NAMED_COLORS,
    OK_KEYWORDS,
    Violation,
    optional_name,
    parse_html,
    slots,
    validate,
)

__all__ = [
    "BLOCK_AT_RULES",
    "COLOR_FUNCTIONS",
    "FORBIDDEN_ATTRS",
    "FORBIDDEN_AT_RULES",
    "FORBIDDEN_FUNCTIONS",
    "FORBIDDEN_TAGS",
    "NAMED_COLORS",
    "OK_KEYWORDS",
    "Violation",
    "optional_name",
    "parse_html",
    "slots",
    "validate",
]
