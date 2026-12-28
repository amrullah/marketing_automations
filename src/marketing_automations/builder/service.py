"""Template Builder orchestration (ADR 0002 #1, #2, #7, #8, #9, #10).

AI is used only here, at design time. Every AI call is priced at the owner's approved prices, logged,
and its output is validated against the contract before it can become a revision.
"""

import copy
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from ..ai import prompts
from ..ai.backend import AIBackend, AIError
from ..ai.config import AIConfig, FeatureModel
from ..ai.images import check_image, image_block, save_reference, shrink
from ..ai.priced import NOT_CONFIGURED, AINotConfigured, PricedAI
from ..brand.resolve import BrandNotAvailable, load_brand
from ..costs.calls import CallLog
from ..costs.pricing import Cost, MissingPrice, PriceSource
from ..rendering.renderer import Renderer
from ..settings import Settings
from ..storage.app_settings import AppSettingsRepository
from ..storage.brands import BrandRepository
from ..storage.templates import Revision, Template, TemplateRepository, new_id
from ..design import contract
from ..design.colors import PRESET_PALETTES, preset
from ..design.compiler import CompileInput, compile_document
from ..design.completeness import add_message, missing_fields, still_missing
from ..design.fields import CATALOG, STYLES, clamp_max_chars
from ..design.guided import InvalidInput, check_inputs
from ..design.models import CANVAS_SIZE, FieldSpec, Manifest, TemplateSettings
from ..design.samples import sample_product
from .request import build_request
from .stress import StressResult, run_stress_test, sample_values

AI_TIME_LIMIT = 600  # seconds; a template call is never resent by the SDK (ADR 0012 #3)


log = logging.getLogger(__name__)


class BuilderError(Exception):
    """A problem the user can read as-is."""


class RoundRejected(BuilderError):
    def __init__(self, message: str, violations: list[str]) -> None:
        super().__init__(message)
        self.violations = violations


class StressFailed(BuilderError):
    def __init__(self, result: StressResult) -> None:
        super().__init__("The stress test failed. Check the results, then fix the template or choose “Save anyway”.")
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
    round_cost_micro_usd: Cost
    total_cost_micro_usd: Cost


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
        self, settings: Settings, templates: TemplateRepository, calls: CallLog, prices: PriceSource,
        backend: AIBackend | None, config: AIConfig | None = None, brands: BrandRepository | None = None,
        app_settings: AppSettingsRepository | None = None,
    ) -> None:
        self.settings, self.templates, self.calls, self.prices = settings, templates, calls, prices
        self.backend, self.config, self.brands = backend, config or AIConfig(), brands
        self.app_settings = app_settings

    # ---- AI plumbing
    def ai_configured(self) -> bool:
        """Whether any model can be used, not only the default."""
        if self.backend is None:
            return False
        check = getattr(self.backend, "configured", None)
        any_usable = getattr(self.config, "any_usable", None)
        if check is not None and any_usable is not None:
            return any_usable(check)
        return PricedAI(self.calls, self.prices, self.backend, self.config).configured("template_create")

    def model_label(self, model_id: str) -> str:
        catalogue = getattr(self.config, "catalogue", None)  # plain AIConfig in scripts and small tests
        model = catalogue.repo.model(model_id) if catalogue else None
        return model.label if model else model_id

    @contextmanager
    def _naming(self, feature: str, model: FeatureModel | None):
        """An AI failure says which model it came from (ADR 0012 #4)."""
        try:
            yield
        except (AIError, RoundRejected) as exc:
            exc.args = (f"{self.model_label((model or self.config.for_feature(feature)).model)}: {exc}",)
            raise

    # ---- the model and effort of each action (ADR 0012 #5)
    def choice_for(self, template: Template, feature: str) -> tuple[dict, str | None]:
        """(model and effort, note). A remembered model that can no longer be used gives the Settings default."""
        default = self.config.current()[feature]
        stored = template.ai_choices.get(feature)
        if not stored:
            return default, None
        problem = self.config.problem(feature, stored)
        if problem:
            return default, f"{problem} The Settings default is selected instead."
        return stored, None

    def check_choice(self, feature: str, choice: dict) -> None:
        if problem := self.config.problem(feature, choice):
            raise BuilderError(problem)

    def model_for(self, template_id: str, feature: str, model: str | None, effort: str | None) -> FeatureModel | None:
        """The model of the next request of this action. A sent choice is checked and remembered."""
        template = self.templates.get(template_id)
        if model:
            choice = {"model": model, "effort": effort}
            self.check_choice(feature, choice)
            self.templates.set_choice(template_id, feature, choice)
        elif template.ai_choices.get(feature):
            choice, _ = self.choice_for(template, feature)
        else:
            return None  # the Settings default, as for any feature
        return self.config.for_choice(choice)

    def check_can_send(self, feature: str, fm: FeatureModel, with_image: bool) -> None:
        """What is known before a draft is started. Raises MissingPrice or BuilderError."""
        self.prices.require(fm.model)
        if fm.fallback:
            self.prices.require(fm.fallback)
        if self.backend is None:
            raise BuilderError(NOT_CONFIGURED)
        check = getattr(self.backend, "configured", None)  # only the app's own backend knows the providers' keys
        if check is not None and not check(fm.provider_id):
            raise BuilderError(self.config.problem(feature, {"model": fm.model, "effort": fm.effort}) or NOT_CONFIGURED)
        if with_image and not fm.image_input:
            raise BuilderError(f"The model “{fm.model}” cannot read images. Choose another model, or work without "
                               "an image.")

    def _call(self, feature: str, template_id: str | None, revision_id: str | None, messages: list[dict],
              schema: dict, validate, model: FeatureModel | None = None,
              spent: list | None = None) -> tuple[dict | None, list[str], int]:
        """One priced, logged AI call. Returns (data, problems, cost_micro_usd)."""
        ai = PricedAI(self.calls, self.prices, self.backend, self.config)
        try:
            return ai.call(feature, messages, schema, validate, system=prompts.system_prompt(),
                           template_id=template_id, revision_id=revision_id, model=model, time_limit=AI_TIME_LIMIT)
        except AINotConfigured as exc:
            raise BuilderError(str(exc)) from None
        finally:  # a failed call costs money too, and a draft keeps its own total
            if spent is not None and ai.last_call_id is not None:
                spent.append(self.calls.cost_of(ai.last_call_id))

    def _round(
        self, *, feature: str, template_id: str, revision_id: str | None, style: str, request: str,
        current: Revision | None, name: str, images: list[bytes], history: list[dict],
        model: FeatureModel | None = None, spent: list | None = None,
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

        total, violations, missing = 0, None, None
        usable: tuple[list[str], Candidate] | None = None  # a first draft that only lacks fields
        hist = [m for m in history[-self.config.history_messages:] if m.get("role") in ("user", "assistant")]
        for attempt in (1, 2):  # one automatic retry, for broken rules or missing fields, costed like any call
            content: list[dict] = [image_block(img) for img in images]
            text = (prompts.round_request_text(style=style, request=request, current=current_view,
                                               violations=violations)
                    if current else prompts.first_draft_text(request, violations, missing))
            content.append({"type": "text", "text": text})
            try:
                data, problems, cost = self._call(feature, template_id, revision_id,
                                                  hist + [{"role": "user", "content": content}],
                                                  prompts.ROUND_SCHEMA, validate, model, spent)
            except (AIError, BuilderError, MissingPrice) as exc:
                if usable is None:
                    raise
                log.warning("The retry for missing fields got no answer: template=%s: %s", template_id, exc)
                break
            total += cost
            if problems:
                violations, missing = problems, None
                continue
            cand = captured["cand"]
            # Only a first draft must be complete: in a change, the owner may ask to remove a field.
            missing, violations = [] if current else missing_fields(cand.html, cand.settings, style), None
            if not missing:
                return cand, total
            if usable is None or len(missing) <= len(usable[0]):  # a tie goes to the retry
                usable = missing, cand
        if usable:
            return usable[1], total
        raise RoundRejected(
            "The AI's design didn't follow the template rules, even after a retry. Your template is unchanged. "
            "Try rewording the request.", violations or [])

    def _outcome(self, tpl: Template, rev: Revision, notes: str, round_cost: int) -> RoundOutcome:
        return RoundOutcome(tpl, rev, notes, round_cost, self.calls.total_for_template(tpl.id))

    # ---- creating
    def create(
        self, *, style: str, name: str | None = None, prompt: str = "", reference: bytes | None = None,
        from_template_id: str | None = None, library_reference=None,
    ) -> RoundOutcome:
        """`library_reference` is a storage.references.ReferenceAd: its stored AI copy is sent and linked (ADR 0007)."""
        if from_template_id:  # duplicate: no AI involved
            tpl, rev = self.templates.duplicate(from_template_id, name)
            return self._outcome(tpl, rev, "Duplicated. Make your changes with the controls or chat.", 0)
        self.check_brief(style, prompt, reference is not None or library_reference is not None)
        images = []
        if library_reference is not None:
            images.append(self.settings.media_path(library_reference.ai_uri).read_bytes())
        elif reference is not None:
            check_image(reference)  # raises InvalidImage
            images.append(shrink(reference))
        tid = new_id()
        spent: list[Cost] = []  # includes a retry that was charged but gave no usable answer
        cand, _ = self.first_draft(template_id=tid, style=style, name=name, prompt=prompt, images=images, spent=spent)
        cost = sum(spent, Cost())
        final_name = (name or cand.ai_name or STYLES[style]["label"]).strip()
        tpl, rev = self.templates.create(template_id=tid, name=final_name, style=style, source="ai_create",
                                         html=cand.html, css=cand.css, settings=cand.settings,
                                         manifest=cand.manifest, note=cand.notes,
                                         reference_id=library_reference.id if library_reference else None,
                                         reference_image_uri=library_reference.image_uri if library_reference else None,
                                         reference_thumb_uri=library_reference.ai_uri if library_reference else None)
        if library_reference is None and reference is not None:
            uri, thumb = save_reference(self.settings, tid, reference)
            self.templates.set_reference(tid, uri, thumb)
            tpl = self.templates.get(tid)
        return self._outcome(tpl, rev, cand.notes, cost)

    def check_guided(self, style: str, inputs: dict[str, str | None]) -> dict[str, str]:
        """The chosen inputs. Refuses an unknown style or option, or a main focus the style does not have."""
        if style not in STYLES:
            raise BuilderError(f"Unknown style '{style}'")
        try:
            return check_inputs(inputs, style)
        except InvalidInput as exc:
            raise BuilderError(str(exc)) from exc

    def check_brief(self, style: str, prompt: str, has_reference: bool,
                    inputs: dict[str, str | None] | None = None) -> dict[str, str]:
        chosen = self.check_guided(style, inputs or {})
        if not prompt.strip() and not has_reference and not chosen:
            raise BuilderError("Choose at least one option, describe the design you want, or pick a reference image.")
        return chosen

    def first_draft(
        self, *, template_id: str, style: str, name: str | None, images: list[bytes], prompt: str = "",
        request: str | None = None, tone: str | None = None, model: FeatureModel | None = None,
        spent: list | None = None,
    ) -> tuple[Candidate, int]:
        """One model's design for a brief. Nothing is stored; its calls are logged against `template_id`.

        `request` is the text built for a round (ADR 0013 #2); without it, one is built from `prompt` alone. A `tone`
        the owner chose is set whatever the AI returns (#4).
        """
        if request is None:
            request = build_request(style=style, inputs={}, tags=[], free_text=prompt, has_reference=bool(images))
        cand, cost = self._round(feature="template_create", template_id=template_id, revision_id=None, style=style,
                                 request=request, current=None, name=name or STYLES[style]["label"], images=images,
                                 history=[], model=model, spent=spent)
        if tone:
            cand.settings["tone"] = tone
        return cand, cost

    # ---- editing with AI
    def edit(self, template_id: str, message: str, history: list[dict] | None = None, *, feature: str = "template_edit",
             source: str = "ai_edit", model: FeatureModel | None = None) -> RoundOutcome:
        if not message.strip():
            raise BuilderError("Type what you'd like to change.")
        tpl, head = self.templates.get(template_id), self.templates.head(template_id)
        with self._naming(feature, model):
            cand, cost = self._round(feature=feature, template_id=template_id, revision_id=head.id, style=tpl.style,
                                     request=message, current=head, name=Manifest.model_validate(head.manifest).name,
                                     images=[], history=history or [], model=model)
        rev = self.templates.add_revision(template_id, source=source, html=cand.html, css=cand.css,
                                          settings=cand.settings, manifest=cand.manifest, note=cand.notes or message)
        return self._outcome(self.templates.get(template_id), rev, cand.notes, cost)

    def suggest(self, template_id: str, model: FeatureModel | None = None) -> tuple[list[dict], int]:
        """Critique the current design. Returns (suggestions, cost). Nothing changes until one is accepted."""
        tpl, head = self.templates.get(template_id), self.templates.head(template_id)
        png = self.render_head_png(template_id)
        image = shrink(png.read_bytes())
        current = {"html": head.html, "css": head.css, "settings": head.settings, "fields": head.manifest["fields"]}
        content = [
            image_block(image),
            {"type": "text", "text": f"Template style: {tpl.style}.\nCurrent template:\n{json.dumps(current, indent=1)}\n\n"
                                     + prompts.SUGGEST_INSTRUCTION},
        ]
        with self._naming("template_suggest", model):
            data, problems, cost = self._call(
                "template_suggest", template_id, head.id, [{"role": "user", "content": content}], prompts.SUGGEST_SCHEMA,
                lambda d: [] if isinstance(d.get("suggestions"), list) else ["suggestions must be a list"], model)
            if problems:
                raise RoundRejected("The AI's suggestions couldn't be used. Nothing was changed. Try again.", problems)
        return data["suggestions"], cost

    def accept_suggestion(self, template_id: str, change_request: str,
                          model: FeatureModel | None = None) -> RoundOutcome:
        return self.edit(template_id, change_request, feature="template_edit", source="ai_suggest", model=model)

    # ---- what the first draft left out
    def missing_note(self, template_id: str) -> dict | None:
        """The fields the first draft lacked and the design still lacks, unless the owner dismissed the notice."""
        if self.app_settings is None or self.app_settings.get(f"missing_note_dismissed:{template_id}"):
            return None
        template = self.templates.get(template_id)
        revisions = {r.id: r for r in self.templates.history(template_id)}
        rev, later = revisions.get(template.head_revision_id), []
        while rev and rev.source != "ai_create":  # back to the draft this version grew from
            later.append(missing_fields(rev.html, rev.settings, template.style))
            rev = revisions.get(rev.parent_id)
        if rev is None:
            return None
        fields = still_missing(missing_fields(rev.html, rev.settings, template.style), later)
        return {"fields": fields, "message": add_message(fields)} if fields else None

    def dismiss_missing_note(self, template_id: str) -> None:
        self.templates.get(template_id)
        self.app_settings.set(f"missing_note_dismissed:{template_id}", {"dismissed": True})

    # ---- controls (no AI)
    def apply_controls(
        self, template_id: str, *, settings: dict | None = None, max_chars: dict[str, int] | None = None,
        product_image_mode: str | None = None, source: str = "controls",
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
        return self.templates.add_revision(template_id, source=source, html=head.html, css=head.css,
                                           settings=new_settings.model_dump(), manifest=manifest.model_dump(),
                                           note="Moved or resized" if source == "drag" else "Changed with controls")

    # ---- preview and checks
    def preview_html(
        self, template_id: str, *, palette: str | None = "light", brand_id: str | None = None, mode: str = "long",
        values: dict[str, str] | None = None, product_uri: str | None = None, settings: dict | None = None,
        token: str = "",
    ) -> str:
        """Live preview document for a sandboxed iframe (assets embedded as data: URIs)."""
        head = self.templates.head(template_id)
        return self.preview_design(head.html, head.css, head.settings if settings is None else settings, head.manifest,
                                   palette=palette, brand_id=brand_id, mode=mode, values=values,
                                   product_uri=product_uri, token=token)

    def preview_design(
        self, html: str, css: str, settings: dict, manifest: dict, *, palette: str | None = "light",
        brand_id: str | None = None, mode: str = "long", values: dict[str, str] | None = None,
        product_uri: str | None = None, token: str = "",
    ) -> str:
        try:  # `settings` previews unsaved control changes before they are committed as a revision
            tset = TemplateSettings.model_validate(settings)
        except (ValidationError, KeyError, ValueError) as exc:
            raise BuilderError(f"Invalid setting: {exc}") from exc
        manifest = Manifest.model_validate(manifest)
        vals = {**sample_values(manifest, tset, mode), **(values or {})}
        work = self.settings.media_path(f"builder/samples")
        product = self.settings.media_path(product_uri) if product_uri else sample_product(manifest.product_image_mode, work)
        logo, brand_fonts = None, {}
        if brand_id:
            if self.brands is None:
                raise BrandNotAvailable("Brands are not available here")
            brand = load_brand(self.brands, self.settings, brand_id)
            colors, logo, brand_fonts = brand.color_set(), brand.logo_path, brand.fonts
        else:
            if palette not in PRESET_PALETTES:
                raise BuilderError(f"Unknown palette '{palette}'")
            colors = preset(palette)
        return compile_document(CompileInput(
            html=html, css=css, settings=tset, values=vals, colors=colors, product_image=product,
            logo=logo, brand_fonts=brand_fonts, asset_mode="data", report_token=token))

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
    def save(self, template_id: str, name: str | None = None, force: bool = False) -> tuple[Template, StressResult]:
        """Save = stress test on the head revision, then publish.

        A failed test stops the save unless `force` is set (the user's final call). Contrast warnings never block.
        """
        result, _ = self.run_checks(template_id)
        if not result.passed and not force:
            raise StressFailed(result)
        if name is not None and not name.strip():
            raise BuilderError("Give the template a name.")
        return self.templates.publish(template_id, name.strip() if name else None), result
