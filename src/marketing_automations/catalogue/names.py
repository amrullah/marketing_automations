"""Rules about model names (ADR 0011 #5, #8, #9)."""

import re
from datetime import datetime

_DATE = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8}|\d{4})$")
_FORMATS = {10: "%Y-%m-%d", 8: "%Y%m%d"}
_RESPONSES_ONLY = re.compile(r"(-pro(-|$)|codex)")

RESPONSES_REASON = ("This model needs OpenAI's newer connection type (the Responses API), which this tool does not "
                    "support. OpenAI's “pro” and codex models cannot be added.")


def _date_suffix(name: str) -> str | None:
    m = _DATE.search(name)
    if m is None:
        return None
    digits = m.group(1)
    if len(digits) == 4:  # month and day only; 2000 is a leap year, so 0229 counts too
        digits = "2000" + digits
    try:
        datetime.strptime(digits, _FORMATS[len(digits)])
    except ValueError:
        return None
    return m.group(0)


def has_date_suffix(name: str) -> bool:
    return _date_suffix(name) is not None


def is_dated_version(name: str, base: str) -> bool:
    """True for `base` followed by a date only, such as gpt-5.5-2026-04-23 for gpt-5.5."""
    suffix = _date_suffix(name)
    return suffix is not None and name == base + suffix


def needs_responses_api(provider_id: str, name: str) -> bool:
    """Known from the name alone, so it also holds when the price list cannot be reached."""
    return provider_id == "openai" and _RESPONSES_ONLY.search(name) is not None
