"""Validate generate-form input against a template's manifest (ADR 0002 #6)."""

from dataclasses import dataclass

from ..builder.fields import CATALOG
from ..builder.models import Manifest, TemplateSettings


class ValuesInvalid(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class FormField:
    key: str
    label: str
    kind: str
    required: bool
    max_chars: int


def form_fields(manifest: Manifest, settings: TemplateSettings) -> list[FormField]:
    """The fields the generate form asks for: hidden optional elements are left out."""
    hidden = set(settings.hidden)
    out = []
    for spec in manifest.fields:
        if spec.key in hidden:
            continue
        cat = CATALOG[spec.key]
        out.append(FormField(spec.key, cat.label, cat.kind, spec.required, spec.max_chars))
    return out


def validate_values(manifest: Manifest, settings: TemplateSettings, raw: dict) -> dict[str, str]:
    """Return clean text values for one variation, or raise ValuesInvalid listing every problem."""
    allowed = {f.key: f for f in form_fields(manifest, settings) if f.kind != "image"}
    errors: list[str] = []
    clean: dict[str, str] = {}
    for key in raw:
        if key not in allowed:
            errors.append(f"'{key}' is not a field of this template")
    for key, f in allowed.items():
        value = raw.get(key, "")
        if not isinstance(value, str):
            errors.append(f"{f.label} must be text")
            continue
        value = value.strip()
        if f.kind == "rating":
            if value == "" and not f.required:
                continue
            if value not in {"1", "2", "3", "4", "5"}:
                errors.append(f"{f.label} must be a number from 1 to 5")
                continue
        elif not value:
            if f.required:
                errors.append(f"{f.label} must not be empty")
            continue
        elif len(value) > f.max_chars:
            errors.append(f"{f.label} is {len(value)} characters; the maximum is {f.max_chars}")
            continue
        clean[key] = value
    if errors:
        raise ValuesInvalid(errors)
    return clean
