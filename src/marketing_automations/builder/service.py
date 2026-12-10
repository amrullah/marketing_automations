"""Template Builder orchestration (ADR 0002 #1, #2, #7, #8, #9, #10).

AI is used only here, at design time. Every AI call is priced from the owner's price list, logged,
and its output is validated against the contract before it can become a revision.
"""

import base64
import copy
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from ..ai import prompts
from ..ai.backend import AIBackend, AIError, AIRefused, AIRequest
from ..ai.config import AIConfig
from ..ai.images import check_image, save_reference, shrink
from ..brand.loader import load_brand
from ..costs.calls import CallLog, CallPart
from ..costs.pricing import PriceList
from ..engine.renderer import Renderer
from ..settings import Settings
from ..storage.templates import Revision, Template, TemplateRepository, new_id
from . import contract
from .colors import PRESET_PALETTES, preset
from .compiler import CompileInput, compile_document
from .fields import CATALOG, STYLES, clamp_max_chars
from .models import CANVAS_SIZE, FieldSpec, Manifest, TemplateSettings
from .samples import sample_product
from .stress import StressResult, run_stress_test, sample_values


log = logging.getLogger(__name__)


class BuilderError(Exception):
    """A problem the user can read as-is."""


class RoundRejected(BuilderError):
    def __init__(self, message: str, violations: list[str]) -> None:
        super().__init__(message)
        self.violations = violations


class StressFailed(BuilderError):
    def __init__(self, result: StressResult) -> None:
        super().__init__("The template can't be saved yet: some text overflows or is cut off. See the test results.")
        self.result = result


@dataclass
class Candidate:
    html: str
    css: str
    settings: dict
    manifest: dict
    notes: str
    ai_name: str = ""


@dataclass
class RoundOutcome:
    template: Template
    revision: Revision
    notes: str
    round_cost_micro_usd: int
    total_cost_micro_usd: int


# ---------------------------------------------------------------- pure helpers

def deep_merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _in_optional(el) -> bool:
    return el.get("data-optional") is not None or el.find_parent(attrs={"data-optional": True}) is not None


def build_manifest(
    html: str, *, name: str, style: str, hints: dict[str, int], mode: str, previous: Manifest | None
) -> Manifest:
    """The manifest is tool-owned: slots come from the markup, lengths from earlier values, hints, or catalog defaults."""
    soup = contract.parse_html(html)
    specs, seen = [], set()
    for el in contract.slots(soup):
        key = el["data-slot"]
        if key == "logo" or key in seen or key not in CATALOG:
            continue
        seen.add(key)
        kind = CATALOG[key].kind
        prev = previous.field(key) if previous else None
        if kind == "text":
            chars = prev.max_chars if prev and prev.max_chars else clamp_max_chars(key, hints.get(key))
        else:
            chars = 0
        specs.append(FieldSpec(key=key, required=not _in_optional(el), max_chars=chars))
    return Manifest(name=name, style=style, fields=specs, product_image_mode=mode)


def _validation_messages(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]


def check_candidate(
    data: dict, *, base_settings: dict, name: str, style: str, previous: Manifest | None, mode_default: str
) -> tuple[list[str], Candidate | None]:
    """Validate one AI answer. Returns (problems, candidate); candidate is set only when there are no problems."""
    errors: list[str] = []
    html, css = data.get("html"), data.get("css")
    if not isinstance(html, str) or not isinstance(css, str):
        return ["The answer must include both html and css as text."], None
    errors += [str(v) for v in contract.validate(html, css)]

    try:
        patch = json.loads(data.get("settings_patch") or "{}")
        if not isinstance(patch, dict):
            raise ValueError("not an object")
    except (json.JSONDecodeError, ValueError):
        errors.append("settings_patch must be a JSON object written as a string.")
        patch = {}
    merged = deep_merge(base_settings, patch)
    try:
        settings = TemplateSettings.model_validate(merged)
    except ValidationError as exc:
        errors += [f"settings: {m}" for m in _validation_messages(exc)]
        settings = None
    except KeyError as exc:  # an unknown font id surfaces as KeyError from the font catalog
        errors.append(f"settings: {exc.args[0]}")
        settings = None
    except ValueError as exc:
        errors.append(f"settings: {exc}")
        settings = None

    hints = {f["key"]: f["max_chars"] for f in data.get("fields", []) if isinstance(f, dict) and "key" in f}
    manifest = None
    if not errors:
        mode = data.get("product_image_mode") or (previous.product_image_mode if previous else mode_default)
        try:
            manifest = build_manifest(html, name=name, style=style, hints=hints, mode=mode, previous=previous)
        except ValidationError as exc:
            errors += [f"fields: {m}" for m in _validation_messages(exc)]
        else:
            if not manifest.fields:
                errors.append("The template must use at least one field slot (data-slot).")
    if errors or settings is None or manifest is None:
        return errors, None
    return [], Candidate(html, css, settings.model_dump(), manifest.model_dump(), str(data.get("notes") or ""),
                      str(data.get("name") or "").strip()[:80])


# ---------------------------------------------------------------- service

class BuilderService:
    def __init__(
        self, settings: Settings, templates: TemplateRepository, calls: CallLog, prices: PriceList,
        backend: AIBackend | None, config: AIConfig | None = None,
    ) -> None:
        self.settings, self.templates, self.calls, self.prices = settings, templates, calls, prices
        self.backend, self.config = backend, config or AIConfig()

    # ---- AI plumbing
    def _call(self, feature: str, template_id: str | None, revision_id: str | None, messages: list[dict],
              schema: dict, validate) -> tuple[dict | None, list[str], int]:
        """One priced, logged AI call. Returns (data, problems, cost_micro_usd)."""
        fm = self.config.for_feature(feature)
        self.prices.require(fm.model)  # no price entry, no call
        self.prices.require(fm.fallback)
        if self.backend is None:
            raise BuilderError("The AI is not set up. Put ANTHROPIC_API_KEY=... in the .env file in the project folder and restart the app.")
        req = AIRequest(fm.model, fm.fallback, fm.effort, prompts.system_prompt(), messages, schema,
                        self.config.max_tokens)
        try:
            result = self.backend.complete(req)
        except AIError as exc:
            log.error("AI call failed: feature=%s template=%s revision=%s model=%s: %s", feature, template_id,
                      revision_id, fm.model, exc)
            self.calls.record(feature=feature, requested_model=fm.model, parts=[], status="error",
                              template_id=template_id, revision_id=revision_id)
            raise
        parts = [CallPart(self.prices.require(p.model), p.usage) for p in result.parts]
        problems: list[str] = []
        if result.data is None:
            status = "refused" if result.stop_reason == "refusal" else "error"
        else:
            problems = validate(result.data)
            status = "invalid_output" if problems else "ok"
        logged = self.calls.record(feature=feature, requested_model=fm.model, parts=parts, status=status,
                                   template_id=template_id, revision_id=revision_id, request_id=result.request_id)
        log.info("AI call logged: feature=%s template=%s model=%s status=%s cost_micro_usd=%s request_id=%s",
                 feature, template_id, fm.model, status, logged.cost_micro_usd, result.request_id)
        if problems:
            log.warning("AI output broke the contract (template=%s): %s", template_id, "; ".join(problems[:5]))
        if result.data is None:
            exc = AIRefused if status == "refused" else AIError
            raise exc(result.error or "The AI did not return a usable answer.")
        return result.data, problems, logged.cost_micro_usd

    def _round(
        self, *, feature: str, template_id: str, revision_id: str | None, style: str, request: str,
        current: Revision | None, name: str, images: list[bytes], history: list[dict],
    ) -> tuple[Candidate, int]:
        previous = Manifest.model_validate(current.manifest) if current else None
        base_settings = current.settings if current else TemplateSettings().model_dump()
        current_view = None
        if current:
            current_view = {"html": current.html, "css": current.css, "settings": current.settings,
                            "fields": [f for f in current.manifest["fields"]],
                            "product_image_mode": current.manifest["product_image_mode"]}
        captured: dict = {}

        def validate(data: dict) -> list[str]:
            errs, cand = check_candidate(data, base_settings=base_settings, name=name, style=style,
                                         previous=previous, mode_default="cutout")
            captured["cand"] = cand
            return errs

        total, violations = 0, None
        hist = [m for m in history[-self.config.history_messages:] if m.get("role") in ("user", "assistant")]
        for attempt in (1, 2):
            content: list[dict] = [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.standard_b64encode(img).decode()}}
                for img in images
            ]
            content.append({"type": "text", "text": prompts.round_request_text(
                style=style, request=request, current=current_view, violations=violations)})
            data, problems, cost = self._call(feature, template_id, revision_id, hist + [{"role": "user", "content": content}],
                                              prompts.ROUND_SCHEMA, validate)
            total += cost
            if not problems:
                return captured["cand"], total
            violations = problems  # one automatic retry with the errors fed back, logged and costed like any call
        raise RoundRejected(
            "The AI's design didn't follow the template rules, even after a retry. Your template is unchanged. "
            "Try rewording the request.", violations or [])

    def _outcome(self, tpl: Template, rev: Revision, notes: str, round_cost: int) -> RoundOutcome:
        return RoundOutcome(tpl, rev, notes, round_cost, self.calls.total_for_template(tpl.id))

    # ---- creating
    def create(
        self, *, style: str, name: str | None = None, prompt: str = "", reference: bytes | None = None,
        from_template_id: str | None = None,
    ) -> RoundOutcome:
        if from_template_id:  # duplicate: no AI involved
            tpl, rev = self.templates.duplicate(from_template_id, name)
            return self._outcome(tpl, rev, "Duplicated. Make your changes with the controls or chat.", 0)
        if style not in STYLES:
            raise BuilderError(f"Unknown style '{style}'")
        if not prompt.strip() and reference is None:
            raise BuilderError("Describe the design you want, or upload a reference image.")
        images = []
        if reference is not None:
            check_image(reference)  # raises InvalidImage
            images.append(shrink(reference))
        tid = new_id()
        request = prompt.strip() or "Design a template inspired by the attached reference ad (layout, composition, mood). " \
                                    "Treat it as inspiration, not something to copy exactly."
        if prompt.strip() and reference is not None:
            request += "\nThe attached image is a reference ad: use it as inspiration for layout, composition and mood."
        cand, cost = self._round(feature="template_create", template_id=tid, revision_id=None, style=style,
                                 request=request, current=None, name=name or STYLES[style]["label"],
                                 images=images, history=[])
        final_name = (name or cand.ai_name or STYLES[style]["label"]).strip()
        tpl, rev = self.templates.create(template_id=tid, name=final_name, style=style, source="ai_create",
                                         html=cand.html, css=cand.css, settings=cand.settings,
                                         manifest=cand.manifest, note=cand.notes)
        if reference is not None:
            uri, thumb = save_reference(self.settings, tid, reference)
            self.templates.set_reference(tid, uri, thumb)
            tpl = self.templates.get(tid)
        return self._outcome(tpl, rev, cand.notes, cost)

    # ---- editing with AI
    def edit(self, template_id: str, message: str, history: list[dict] | None = None, *, feature: str = "template_edit",
             source: str = "ai_edit") -> RoundOutcome:
        if not message.strip():
            raise BuilderError("Type what you'd like to change.")
        tpl, head = self.templates.get(template_id), self.templates.head(template_id)
        cand, cost = self._round(feature=feature, template_id=template_id, revision_id=head.id, style=tpl.style,
                                 request=message, current=head, name=Manifest.model_validate(head.manifest).name,
                                 images=[], history=history or [])
        rev = self.templates.add_revision(template_id, source=source, html=cand.html, css=cand.css,
                                          settings=cand.settings, manifest=cand.manifest, note=cand.notes or message)
        return self._outcome(self.templates.get(template_id), rev, cand.notes, cost)

    def suggest(self, template_id: str) -> tuple[list[dict], int]:
        """Critique the current design. Returns (suggestions, cost). Nothing changes until one is accepted."""
        tpl, head = self.templates.get(template_id), self.templates.head(template_id)
        png = self.render_head_png(template_id)
        image = shrink(png.read_bytes())
        current = {"html": head.html, "css": head.css, "settings": head.settings, "fields": head.manifest["fields"]}
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.standard_b64encode(image).decode()}},
            {"type": "text", "text": f"Template style: {tpl.style}.\nCurrent template:\n{json.dumps(current, indent=1)}\n\n"
                                     + prompts.SUGGEST_INSTRUCTION},
        ]
        data, _, cost = self._call("template_suggest", template_id, head.id, [{"role": "user", "content": content}],
                                   prompts.SUGGEST_SCHEMA, lambda d: [] if isinstance(d.get("suggestions"), list)
                                   else ["suggestions must be a list"])
        return data["suggestions"], cost

    def accept_suggestion(self, template_id: str, change_request: str) -> RoundOutcome:
        return self.edit(template_id, change_request, feature="template_edit", source="ai_suggest")

    # ---- controls (no AI)
    def apply_controls(
        self, template_id: str, *, settings: dict | None = None, max_chars: dict[str, int] | None = None,
        product_image_mode: str | None = None,
    ) -> Revision:
        head = self.templates.head(template_id)
        try:
            new_settings = TemplateSettings.model_validate(settings if settings is not None else head.settings)
        except (ValidationError, KeyError, ValueError) as exc:
            raise BuilderError(f"Invalid setting: {exc}") from exc
        manifest = Manifest.model_validate(head.manifest)
        fields = []
        for f in manifest.fields:
            chars = f.max_chars
            if max_chars and f.key in max_chars and CATALOG[f.key].kind == "text":
                chars = clamp_max_chars(f.key, max_chars[f.key])
            fields.append(FieldSpec(key=f.key, required=f.required, max_chars=chars))
        manifest = manifest.model_copy(update={"fields": fields,
                                               "product_image_mode": product_image_mode or manifest.product_image_mode})
        return self.templates.add_revision(template_id, source="controls", html=head.html, css=head.css,
                                           settings=new_settings.model_dump(), manifest=manifest.model_dump(),
                                           note="Changed with controls")

    # ---- preview and checks
    def preview_html(
        self, template_id: str, *, palette: str | None = "light", brand_id: str | None = None, mode: str = "long",
        values: dict[str, str] | None = None, product_uri: str | None = None, settings: dict | None = None,
    ) -> str:
        """Live preview document for a sandboxed iframe (assets embedded as data: URIs)."""
        head = self.templates.head(template_id)
        try:  # `settings` previews unsaved control changes before they are committed as a revision
            tset = TemplateSettings.model_validate(settings if settings is not None else head.settings)
        except (ValidationError, KeyError, ValueError) as exc:
            raise BuilderError(f"Invalid setting: {exc}") from exc
        manifest = Manifest.model_validate(head.manifest)
        vals = {**sample_values(manifest, tset, mode), **(values or {})}
        work = self.settings.media_path(f"builder/samples")
        product = self.settings.media_path(product_uri) if product_uri else sample_product(manifest.product_image_mode, work)
        logo, brand_fonts = None, {}
        if brand_id:
            brand = load_brand(brand_id, self.settings.clients_dir)
            colors, logo, brand_fonts = brand.color_set(), brand.logo_path, brand.fonts
        else:
            if palette not in PRESET_PALETTES:
                raise BuilderError(f"Unknown palette '{palette}'")
            colors = preset(palette)
        return compile_document(CompileInput(
            html=head.html, css=head.css, settings=tset, values=vals, colors=colors, product_image=product,
            logo=logo, brand_fonts=brand_fonts, asset_mode="data"))

    def run_checks(self, template_id: str) -> tuple[StressResult, str]:
        head = self.templates.head(template_id)
        folder = f"builder/stress/{template_id}"
        result = run_stress_test(
            html=head.html, css=head.css, settings=TemplateSettings.model_validate(head.settings),
            manifest=Manifest.model_validate(head.manifest), work_dir=self.settings.media_path(folder))
        return result, folder

    def render_head_png(self, template_id: str) -> Path:
        head = self.templates.head(template_id)
        tset, manifest = TemplateSettings.model_validate(head.settings), Manifest.model_validate(head.manifest)
        work = self.settings.media_path(f"builder/stress/{template_id}")
        work.mkdir(parents=True, exist_ok=True)
        doc = compile_document(CompileInput(
            html=head.html, css=head.css, settings=tset, values=sample_values(manifest, tset, "long"),
            colors=preset("light"), product_image=sample_product(manifest.product_image_mode, work)))
        html_path, png = work / "current.html", work / "current.png"
        html_path.write_text(doc, encoding="utf-8")
        with Renderer() as r:
            r.render(html_path, png, CANVAS_SIZE)
        return png

    # ---- saving
    def save(self, template_id: str, name: str | None = None) -> tuple[Template, StressResult]:
        """Save = stress test on the head revision, then publish. Contrast warnings never block."""
        result, _ = self.run_checks(template_id)
        if not result.passed:
            raise StressFailed(result)
        if name is not None and not name.strip():
            raise BuilderError("Give the template a name.")
        return self.templates.publish(template_id, name.strip() if name else None), result
