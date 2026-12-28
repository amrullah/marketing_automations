"""The request text of a first draft, built from the brief (ADR 0013 #2).

The same function builds the text that the form shows and the text that is sent, so they cannot differ.
"""

from ..design.fields import CATALOG, STYLES
from ..design.guided import INPUTS, get, theme_hints


def _join(words: list[str]) -> str:
    *rest, last = words
    return f"{', '.join(rest)} and {last}" if rest else last


def _choices(section: str, inputs: dict[str, str]) -> list[str]:
    return [f"{i.request_label or i.label}: {i.option(inputs[i.id]).wording}"
            for i in INPUTS if i.section == section and i.id in inputs]


def _priority(inputs: dict[str, str], *, themes: bool, notes: bool, has_reference: bool) -> list[str]:
    """What the owner chose wins over everything it could conflict with."""
    others = [name for name, there in (("the owner's notes", notes), ("the themes", themes),
                                       ("the reference image", has_reference)) if there]
    if not inputs or not others:
        return []
    chosen = [i.label.lower() for i in INPUTS if i.id in inputs]
    return [f"These choices take priority over {_join(others)}: {_join(chosen)}."]


def build_request(*, style: str, inputs: dict[str, str], tags: list[str], free_text: str, has_reference: bool) -> str:
    """`inputs` are checked already (design.guided.check_inputs). Undecided inputs are simply absent."""
    notes, themes = free_text.strip(), theme_hints(tags, inputs)
    fields = ", ".join(CATALOG[k].label for k in STYLES[style]["fields"])
    content = [f"Design a first draft in the style {STYLES[style]['label']} ({style}).",
               f"Always include, visibly: {fields}.", *_choices("content", inputs)]
    layout = ["Compose the layout around these fields. Nothing may cover the product or a text.",
              *_choices("layout", inputs)]
    look = _choices("look", inputs)
    if themes:
        look.append(f"Themes to hint at in shapes and mood: {', '.join(themes)}.")
    if has_reference:
        look.append("The attached reference image is a reference ad. Use it as inspiration for layout, composition and "
                    "mood, not as something to copy exactly.")
    if notes:
        look.append(f"The owner's notes: {notes}")
    look += _priority(inputs, themes=bool(themes), notes=bool(notes), has_reference=has_reference)
    if not look:
        look = ["Your choice, fitting the style."]
    return "\n\n".join(f"{name}\n" + "\n".join(lines)
                       for name, lines in (("CONTENT", content), ("LAYOUT", layout), ("LOOK", look)))


def round_changes(before: dict, after: dict) -> list[str]:
    """What the owner changed between two rounds, in plain words."""
    out = []
    gone = [t for t in before["tags_used"] if t not in after["tags_used"]]
    back = [t for t in after["tags_used"] if t not in before["tags_used"]]
    if gone:
        out.append(f"Removed: {', '.join(gone)}")
    if back:
        out.append(f"Put back: {', '.join(back)}")
    for i in INPUTS:
        old, new = before["inputs"].get(i.id), after["inputs"].get(i.id)
        if old != new:
            out.append(f"{i.label}: {_choice_label(i.id, new)}")
    if before["free_text"].strip() != after["free_text"].strip():
        out.append("Description changed")
    return out or ["Same request"]


def _choice_label(input_id: str, option_id: str | None) -> str:
    option = get(input_id).option(option_id) if option_id else None
    if option is None:
        return option_id or "let the AI decide"
    return option.label if option.label.startswith("3D") else option.label.lower()
