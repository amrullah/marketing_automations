"""Pure rules for draft creatives: the review rubric's validation, the mismatch report and recorded outcomes."""

from ..builder.models import Manifest, TemplateSettings
from ..engine.values import FormField, form_fields

RUBRIC_KEYS = ("hook", "cta", "visual_style", "text_amount", "pushiness")


def reviewable_fields(manifest: Manifest, settings: TemplateSettings) -> dict[str, FormField]:
    """Text fields shown on the image. Ratings and images are not reviewed (ADR 0005 #2)."""
    return {f.key: f for f in form_fields(manifest, settings) if f.kind not in ("image", "rating")}


def validate_review(data: dict, fields: dict[str, FormField], values: dict[str, str]) -> list[str]:
    """Problems with a model answer; fed back for one retry (ADR 0005 #5)."""
    items = data.get("items")
    if not isinstance(items, list):
        return ["items must be a list"]
    problems: list[str] = []
    keys = [i.get("key") for i in items if isinstance(i, dict)]
    if sorted(keys, key=str) != sorted(RUBRIC_KEYS):
        problems.append(f"return exactly one item for each of {', '.join(RUBRIC_KEYS)} (got {keys})")
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("verdict") not in ("fine", "needs_work"):
            problems.append(f"{item.get('key')}: verdict must be fine or needs_work")
        for s in item.get("suggestions") or []:
            field, text = s.get("field"), s.get("suggested")
            if field not in fields:
                problems.append(f"{item.get('key')}: '{field}' is not a text field of this template "
                                f"(use one of {', '.join(fields)})")
            elif not isinstance(text, str) or not text.strip():
                problems.append(f"{item.get('key')}: the suggestion for {field} is empty")
            elif len(text) > fields[field].max_chars:
                problems.append(f"{item.get('key')}: the suggestion for {field} is {len(text)} characters; "
                                f"the maximum is {fields[field].max_chars}")
            elif text == values.get(field, ""):
                problems.append(f"{item.get('key')}: the suggestion for {field} is the same as the current text")
    return problems


def number_suggestions(data: dict, values: dict[str, str]) -> list[dict]:
    """Give each suggestion a stable id (<item key>.<index>) and fill `current` from the reviewed revision."""
    out = []
    for item in data["items"]:
        suggestions = [
            {"id": f"{item['key']}.{n}", "field": s["field"], "current": values.get(s["field"], ""),
             "suggested": s["suggested"]}
            for n, s in enumerate(item.get("suggestions") or [])
        ]
        out.append({"key": item["key"], "verdict": item["verdict"], "why": item["why"], "suggestions": suggestions})
    out.sort(key=lambda i: RUBRIC_KEYS.index(i["key"]))
    return out


def classify_outcome(head_value: str, *, before: str, suggested: str) -> str:
    if head_value == suggested:
        return "kept"
    if head_value == before:
        return "undone"
    return "edited_after_apply"


def mismatch_report(manifest: Manifest, settings: TemplateSettings, values: dict[str, str]) -> dict:
    """What no longer fits the published template. Nothing is dropped; the owner is shown it (ADR 0005 #7)."""
    shown = {f.key: f for f in form_fields(manifest, settings) if f.kind != "image"}
    return {
        "removed": [k for k in values if k not in shown],
        "missing_required": [f.label for k, f in shown.items() if f.required and not values.get(k, "").strip()],
        "over_max": [{"field": f.label, "length": len(values[k]), "max": f.max_chars}
                     for k, f in shown.items() if len(values.get(k, "")) > f.max_chars],
    }
