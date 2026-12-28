"""Whether a first draft has all of its style's fields (improvement: complete first drafts).

A field counts when its slot is in the design and no optional element around it is switched off.
The logo is not a style field.
"""

from .contract import optional_name, parse_html, slots
from .fields import CATALOG, STYLES


def missing_fields(html: str, settings: dict, style: str) -> list[str]:
    """The style's fields that are absent or hidden, in the style's order. An unknown style requires none."""
    wanted = STYLES.get(style, {}).get("fields", [])
    hidden = set(settings.get("hidden") or [])
    visible = {
        el["data-slot"] for el in slots(parse_html(html))
        if not any(node.get("data-optional") is not None and optional_name(node) in hidden
                   for node in (el, *el.parents))
    }
    return [key for key in wanted if key not in visible]


def still_missing(first_draft: list[str], later: list[list[str]]) -> list[str]:
    """What the first draft lacked and no later version had. One added and then removed stays quiet."""
    return [key for key in first_draft if all(key in missing for missing in later)]


def _phrase(key: str) -> str:
    name = CATALOG[key].label.lower()
    if key.startswith("benefit_"):
        return name
    return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"


def add_message(keys: list[str]) -> str:
    """The chat message suggested to the owner. It is never sent by the tool."""
    *rest, last = [_phrase(k) for k in keys]
    wanted = f"{', '.join(rest)} and {last}" if rest else last
    covers = "it doesn't cover" if not rest else "nothing covers"
    return f"Add {wanted} in the open space. Keep the background and make sure {covers} any text."
