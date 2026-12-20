"""Draft creatives on the Generate page: save, preview, review, apply and generate (ADR 0005)."""

import base64
import hashlib
import json
from pathlib import Path

from ..ai.config import AIConfig
from ..ai.images import shrink
from ..ai.priced import AINotConfigured, PricedAI
from ..brand.resolve import BrandNotAvailable, load_brand
from ..builder.models import CANVAS_SIZE, Manifest, TemplateSettings
from ..builder.samples import sample_product
from ..costs.calls import CallLog
from ..costs.pricing import PriceList
from ..engine.compose import creative_document
from ..engine.renderer import Renderer
from ..engine.service import TemplateNotAvailable, check_product_image, check_template_brand, create_run
from ..engine.values import form_fields
from ..settings import Settings
from ..storage.brands import BrandRepository
from ..storage.creatives import Creative, CreativeNotFound, CreativeRepository, CreativeRevision
from ..storage.db import RunRecord, RunRepository
from ..storage.templates import Revision, TemplateRepository
from . import prompts
from .rules import classify_outcome, mismatch_report, number_suggestions, reviewable_fields, validate_review


class ReviewFailed(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("The AI review did not return a usable answer. Try again.")
        self.problems = problems


class StaleSuggestions(Exception):
    def __init__(self, ids: list[str]) -> None:
        super().__init__("Text changed since the review: " + ", ".join(ids))
        self.ids = ids


class ReviewNotConfigured(Exception):
    pass


class CreativeService:
    def __init__(
        self, settings: Settings, repo: CreativeRepository, runs: RunRepository, templates: TemplateRepository,
        brands: BrandRepository, calls: CallLog, prices: PriceList, backend,
    ) -> None:
        self.settings, self.repo, self.runs, self.templates = settings, repo, runs, templates
        self.brands, self.calls, self.prices, self.backend = brands, calls, prices, backend

    # ---- drafts
    def start(self, brand_id: str, template_id: str, values: dict[str, str], product_image_uri: str | None = None) -> Creative:
        load_brand(self.brands, self.settings, brand_id)  # raises BrandNotAvailable
        self._published(template_id)
        check_template_brand(self.templates.get(template_id), brand_id)
        return self.repo.create(brand_id, template_id, values, product_image_uri)

    def save(self, creative_id: str, values: dict[str, str], product_image_uri=...) -> CreativeRevision:
        return self.repo.add_revision(creative_id, "edit", values, product_image_uri)

    def set_product_image(self, creative_id: str, data: bytes) -> CreativeRevision:
        ext = check_product_image(data)  # raises InvalidProductImage
        uri = f"creatives/{hashlib.sha256(data).hexdigest()[:24]}{ext}"
        path = self.settings.media_path(uri)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return self.repo.add_revision(creative_id, "edit", self.repo.head(creative_id).values, uri)

    # ---- preview and the rendered image
    def preview(self, creative_id: str, values: dict[str, str] | None, product_image_uri: str | None = None) -> str:
        creative, head = self.repo.get(creative_id), self.repo.head(creative_id)
        return self.preview_for(creative.brand_id, creative.template_id, head.values if values is None else values,
                                product_image_uri or head.product_image_uri)

    def preview_for(self, brand_id: str, template_id: str, values: dict[str, str], product_image_uri: str | None) -> str:
        """The preview before a draft exists, and the one behind a draft's: the same compile as generation (ADR 0005 #1)."""
        revision = self._published(template_id)
        check_template_brand(self.templates.get(template_id), brand_id)
        brand = load_brand(self.brands, self.settings, brand_id)
        return creative_document(revision, brand, values, self._product_path(revision, product_image_uri), "data")

    def _product_path(self, revision: Revision, uri: str | None) -> Path | None:
        if uri:
            return self.settings.media_path(uri)
        manifest = Manifest.model_validate(revision.manifest)
        if manifest.field("product_image") is None:
            return None
        return sample_product(manifest.product_image_mode, self.settings.media_path("builder/samples"))

    def _render_png(self, creative: Creative, head: CreativeRevision, revision: Revision) -> bytes:
        brand = load_brand(self.brands, self.settings, creative.brand_id)
        doc = creative_document(revision, brand, head.values, self._product_path(revision, head.product_image_uri), "file")
        work = self.settings.media_path(f"creatives/{creative.id}")
        work.mkdir(parents=True, exist_ok=True)
        html_path, png = work / "review.html", work / "review.png"
        html_path.write_text(doc, encoding="utf-8")
        with Renderer() as r:
            r.render(html_path, png, CANVAS_SIZE)
        return png.read_bytes()

    # ---- AI review
    def review(self, creative_id: str) -> dict:
        creative = self.repo.get(creative_id)
        self.repo.require_open(creative_id)  # a generated draft is a record; review a copy instead
        head = self.repo.head(creative_id)
        revision = self._published(creative.template_id)
        manifest, tset = Manifest.model_validate(revision.manifest), TemplateSettings.model_validate(revision.settings)
        fields = reviewable_fields(manifest, tset)
        brand = load_brand(self.brands, self.settings, creative.brand_id)
        image = shrink(self._render_png(creative, head, revision))
        facts = [{"key": f.key, "label": f.label, "value": head.values.get(f.key, ""), "max_chars": f.max_chars}
                 for f in fields.values()]
        base_text = (f"Brand: {brand.name}\nTemplate style: {self.templates.get(creative.template_id).style}\n"
                     f"Text fields:\n{json.dumps(facts, indent=1)}")
        ai = PricedAI(self.calls, self.prices, self.backend, AIConfig())
        total, problems = 0, []
        for attempt in (1, 2):
            text = base_text if not problems else (
                base_text + "\n\nYour previous answer had these problems. Fix ALL of them and answer again:\n- "
                + "\n- ".join(problems))
            content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                    "data": base64.standard_b64encode(image).decode()}},
                       {"type": "text", "text": text}]
            try:
                data, problems, cost = ai.call(
                    "creative_critique", [{"role": "user", "content": content}], prompts.SCHEMA,
                    lambda d: validate_review(d, fields, head.values), system=prompts.SYSTEM,
                    creative_id=creative_id, creative_revision_id=head.id)
            except AINotConfigured as exc:
                raise ReviewNotConfigured(str(exc)) from None
            total += cost
            if not problems:
                break
        if problems:
            self.repo.add_review(creative_id, head.id, ai.last_call_id, "failed", {"problems": problems, "cost_micro_usd": total})
            raise ReviewFailed(problems)
        result = {"items": number_suggestions(data, head.values), "cost_micro_usd": total}
        return self._review_view(self.repo.add_review(creative_id, head.id, ai.last_call_id, "ok", result))

    @staticmethod
    def _review_view(review) -> dict:
        return {"id": review.id, "creative_id": review.creative_id, "revision_id": review.creative_revision_id,
                "items": review.result["items"], "cost_micro_usd": review.result["cost_micro_usd"],
                "created_at": review.created_at}

    # ---- applying suggestions
    def apply(self, creative_id: str, review_id: str, suggestion_ids: list[str]) -> CreativeRevision:
        review = self.repo.get_review(review_id)
        if review.creative_id != creative_id or review.status != "ok":
            raise CreativeNotFound("That review does not belong to this draft")
        by_id = {s["id"]: s for item in review.result["items"] for s in item["suggestions"]}
        unknown = [i for i in suggestion_ids if i not in by_id]
        if unknown:
            raise CreativeNotFound("Unknown suggestion: " + ", ".join(unknown))
        head = self.repo.head(creative_id)
        stale = [i for i in suggestion_ids if head.values.get(by_id[i]["field"], "") != by_id[i]["current"]]
        if stale:
            raise StaleSuggestions(stale)
        values = dict(head.values)
        for i in suggestion_ids:
            values[by_id[i]["field"]] = by_id[i]["suggested"]
        note = json.dumps({"review_id": review_id, "suggestion_ids": suggestion_ids})
        return self.repo.add_revision(creative_id, "apply", values, note=note)

    # ---- generate
    def generate(self, creative_id: str) -> RunRecord:
        creative = self.repo.require_open(creative_id)
        head = self.repo.head(creative_id)
        revision = self._published(creative.template_id)
        manifest, tset = Manifest.model_validate(revision.manifest), TemplateSettings.model_validate(revision.settings)
        shown = {f.key for f in form_fields(manifest, tset) if f.kind != "image"}
        values = {k: v for k, v in head.values.items() if k in shown}  # fields the template dropped are kept, not rendered
        image = self.settings.media_path(head.product_image_uri).read_bytes() if head.product_image_uri else None
        run = create_run(self.settings, self.runs, self.templates, self.brands, creative.brand_id, creative.template_id,
                         image, [values], creative_revision_id=head.id)
        self.repo.mark_generated(creative_id, run.id)
        self._record_outcomes(creative_id, run.id, head)
        return run

    def _record_outcomes(self, creative_id: str, run_id: str, head: CreativeRevision) -> None:
        """One row per applied suggestion: kept, undone, or edited after applying (ADR 0004 #6)."""
        seen: set[tuple[str, str]] = set()
        rows = []
        for rev in self.repo.revisions(creative_id):
            if rev.source != "apply":
                continue
            note = json.loads(rev.note)
            review = self.repo.get_review(note["review_id"])
            by_id = {s["id"]: s for item in review.result["items"] for s in item["suggestions"]}
            for sid in note["suggestion_ids"]:
                if (review.id, sid) in seen:
                    continue
                seen.add((review.id, sid))
                s = by_id[sid]
                rows.append({"ai_call_id": review.ai_call_id, "field": s["field"], "before": s["current"],
                             "suggested": s["suggested"],
                             "outcome": classify_outcome(head.values.get(s["field"], ""), before=s["current"],
                                                         suggested=s["suggested"])})
        if rows:
            self.repo.record_suggestions(creative_id, run_id, rows)

    # ---- views
    def describe(self, creative_id: str) -> dict:
        c, head = self.repo.get(creative_id), self.repo.head(creative_id)
        revision = self.templates.published(c.template_id)
        mismatch = {"removed": [], "missing_required": [], "over_max": []}
        if revision is not None:
            mismatch = mismatch_report(Manifest.model_validate(revision.manifest),
                                       TemplateSettings.model_validate(revision.settings), head.values)
        review = self.repo.latest_review(creative_id)
        return {
            "id": c.id, "brand": c.brand_id, "template_id": c.template_id, "status": c.status,
            "copied_from_id": c.copied_from_id, "run_id": c.run_id, "created_at": c.created_at, "updated_at": c.updated_at,
            "head": {"id": head.id, "values": head.values, "product_image_uri": head.product_image_uri,
                     "product_image_url": self.settings.media_url(head.product_image_uri) if head.product_image_uri else None},
            "mismatch": mismatch, "review": None if review is None else self._review_view(review),
            "review_costs_micro_usd": self.calls.total_for_creative(creative_id),
            "can_undo": c.status == "open" and self.repo.can_undo(creative_id),
            "can_redo": c.status == "open" and self.repo.can_redo(creative_id),
        }

    def _published(self, template_id: str) -> Revision:
        if not self.templates.exists(template_id):
            raise TemplateNotAvailable(f"Template '{template_id}' not found")
        tpl, revision = self.templates.get(template_id), self.templates.published(template_id)
        if tpl.status != "active" or revision is None:
            raise TemplateNotAvailable(f"Template '{tpl.name}' is not available for generation")
        return revision
