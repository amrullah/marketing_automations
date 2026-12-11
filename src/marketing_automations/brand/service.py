"""Brand kit orchestration (ADR 0003 #2-#8).

Colour extraction never uses AI. The only AI call is the optional "Suggest a font", priced and logged against
the brand (draft or active), so abandoned sessions keep their cost.
"""

import base64
import io

from pydantic import ValidationError

from ..ai import prompts
from ..ai.backend import AIBackend
from ..ai.config import AIConfig
from ..ai.images import check_image
from ..ai.priced import AINotConfigured, PricedAI
from ..builder import fonts as font_catalog
from ..builder.colors import DERIVED_ROLES, resolve
from ..builder.compiler import CompileInput, compile_document, curated
from ..builder.models import Manifest, TemplateSettings
from ..builder.samples import sample_product
from ..builder.stress import sample_values
from ..costs.calls import CallLog
from ..costs.pricing import PriceList
from ..settings import Settings
from ..storage.brands import Brand, BrandRepository, BrandRevision
from ..storage.templates import TemplateNotFound, TemplateRepository
from .extract import crop_image, extract, open_oriented, parse_crop
from .media import BrandInputError, check_brand_file, save_logo, save_reference, thumb_uri_for
from .models import FONT_ROLES, BrandColors, BrandFonts

MAX_NAME = 80


class FontSuggestFailed(BrandInputError):
    pass


def _name(name: str | None) -> str:
    name = (name or "").strip()
    if not name:
        raise BrandInputError("Give the brand a name.")
    if len(name) > MAX_NAME:
        raise BrandInputError(f"The brand name is longer than {MAX_NAME} characters.")
    return name


def _colors(colors: dict) -> BrandColors:
    try:
        bc = BrandColors.model_validate(colors)
        resolve(bc.core(), bc.overrides)
        return bc
    except (ValidationError, ValueError) as exc:
        raise BrandInputError(f"Check the colours: {_plain(exc)}") from None


def _fonts(fonts: dict | None) -> BrandFonts:
    try:
        return BrandFonts.model_validate(fonts or {})
    except ValidationError as exc:
        raise BrandInputError(f"Check the fonts: {_plain(exc)}") from None


def _plain(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg'].removeprefix('Value error, ')}"
                         for e in exc.errors())
    return str(exc)


def resolve_colors(colors: dict) -> dict:
    """All 10 roles for the form: core as given, derived computed (or overridden), with an `auto` flag each."""
    bc = _colors(colors)
    resolved = resolve(bc.core(), bc.overrides).colors
    return {"colors": resolved, "auto": {r: r not in bc.overrides for r in DERIVED_ROLES}}


class BrandService:
    def __init__(
        self, settings: Settings, brands: BrandRepository, templates: TemplateRepository, calls: CallLog,
        prices: PriceList, backend: AIBackend | None, config: AIConfig | None = None,
    ) -> None:
        self.settings, self.brands, self.templates, self.calls = settings, brands, templates, calls
        self.ai = PricedAI(calls, prices, backend, config or AIConfig())

    # ---- creating and images
    def create(self, name: str, reference: bytes | None = None) -> tuple[Brand, dict | None]:
        """A draft brand (so AI costs can attach to it), plus extraction when an image is given."""
        name = _name(name)
        if reference is not None:
            check_image(reference)  # reject a bad image before anything is created
        brand = self.brands.create_draft(name)
        ref = self.upload_reference(brand.id, reference) if reference is not None else None
        return brand, ref

    def upload_reference(self, brand_id: str, data: bytes) -> dict:
        """Store the image and run extraction. Nothing is saved to the brand until the user saves."""
        self.brands.get(brand_id)
        uri, thumb = save_reference(self.settings, brand_id, data)
        return {"uri": uri, "thumb_uri": thumb, "extraction": extract(data)}

    def extract(self, brand_id: str, reference_uri: str, crop=None) -> dict:
        """Re-run extraction on a region of the stored image: free and fast."""
        uri = check_brand_file(self.settings, brand_id, reference_uri, "reference")
        return extract(self.settings.media_path(uri).read_bytes(), crop)

    def upload_logo(self, brand_id: str, data: bytes) -> tuple[str, list[str]]:
        self.brands.get(brand_id)
        return save_logo(self.settings, brand_id, data)

    # ---- saving
    def save(
        self, brand_id: str, *, name: str | None, colors: dict, fonts: dict | None, logo_uri: str | None,
        reference_uri: str | None = None, crop=None, font_crop=None, note: str = "",
    ) -> BrandRevision:
        """Validate the whole kit and create a revision that applies immediately (ADR 0003 #2)."""
        brand = self.brands.get(brand_id)
        name = _name(name or brand.name)
        bc, bf = _colors(colors), _fonts(fonts)
        if not logo_uri:
            raise BrandInputError("Upload the brand's logo before saving.")
        logo_uri = check_brand_file(self.settings, brand_id, logo_uri, "logo")
        thumb = extraction = None
        if reference_uri:
            reference_uri = check_brand_file(self.settings, brand_id, reference_uri, "reference")
            thumb = thumb_uri_for(reference_uri)
            # Recomputed here (deterministic), not trusted from the browser; stored for traceability.
            extraction = extract(self.settings.media_path(reference_uri).read_bytes(), crop)
            extraction["font_crop"] = list(fc) if (fc := parse_crop(font_crop)) else None
        source = "create" if brand.current_revision_id is None else "edit"
        return self.brands.add_revision(
            brand_id, source=source, colors=bc.model_dump(), fonts=bf.model_dump(), logo_uri=logo_uri,
            reference_image_uri=reference_uri, reference_thumb_uri=thumb, extraction=extraction,
            note=(note or "").strip()[:200], name=name,
        )

    # ---- "Suggest a font" (AI, on request only)
    def suggest_fonts(self, brand_id: str, reference_uri: str, text_crop=None) -> tuple[dict, int]:
        """Up to 3 curated fonts per role, from the image (or its text-area crop). Nothing is applied."""
        brand = self.brands.get(brand_id)
        uri = check_brand_file(self.settings, brand_id, reference_uri, "reference")
        thumb = self.settings.media_path(thumb_uri_for(uri))
        im = crop_image(open_oriented(thumb.read_bytes()), parse_crop(text_crop))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
        image = {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.standard_b64encode(buf.getvalue()).decode()}}
        catalogue = font_catalog.catalog()
        captured: dict = {}

        def validate(data: dict) -> list[str]:
            problems, out = [], {}
            for role in FONT_ROLES:
                items = data.get(role)
                if not isinstance(items, list) or not items:
                    problems.append(f"'{role}' must list at least one font")
                    continue
                seen, kept = set(), []
                for it in items:
                    fid = it.get("font_id") if isinstance(it, dict) else None
                    if fid not in catalogue:
                        problems.append(f"'{fid}' is not in the curated font list")
                    elif fid not in seen:
                        seen.add(fid)
                        kept.append({"font_id": fid, "family": catalogue[fid].family,
                                     "why": str(it.get("why") or "").strip()[:300]})
                out[role] = kept[: prompts.MAX_FONT_SUGGESTIONS]
            out["notes"] = str(data.get("notes") or "").strip()[:500]
            captured["out"] = out
            return problems

        total, problems = 0, None
        for _attempt in (1, 2):  # one automatic retry with the problems fed back, costed like any call
            messages = [{"role": "user", "content": [
                image, {"type": "text", "text": prompts.font_request_text(brand.name, problems)}]}]
            try:
                _, problems, cost = self.ai.call(
                    "brand_font_suggest", messages, prompts.font_suggest_schema(), validate,
                    system=prompts.font_system_prompt(), brand_id=brand_id)
            except AINotConfigured as exc:
                raise BrandInputError(str(exc)) from None
            total += cost
            if not problems:
                return captured["out"], total
        raise FontSuggestFailed("The AI's font suggestion couldn't be used, even after a retry. Nothing was "
                                "changed. Try again, or pick fonts yourself.")

    # ---- live preview (visual only, no fit check: ADR 0003 #8, #10)
    def preview_html(self, template_id: str, *, colors: dict, fonts: dict | None, logo_uri: str | None) -> str:
        """A saved template's published revision, rendered with unsaved brand values, for a sandboxed iframe."""
        tpl = self.templates.get(template_id)  # raises TemplateNotFound
        rev = self.templates.published(template_id)
        if rev is None or tpl.status != "active":
            raise TemplateNotFound(template_id)
        tset, manifest = TemplateSettings.model_validate(rev.settings), Manifest.model_validate(rev.manifest)
        bc, bf = _colors(colors), _fonts(fonts)
        logo = self.settings.media_path(check_brand_file(self.settings, None, logo_uri, "logo")) if logo_uri else None
        brand_fonts = {r: curated(getattr(bf, r)) for r in FONT_ROLES if getattr(bf, r)}
        work = self.settings.media_path("builder/samples")
        return compile_document(CompileInput(
            html=rev.html, css=rev.css, settings=tset, values=sample_values(manifest, tset, "long"),
            colors=resolve(bc.core(), bc.overrides), product_image=sample_product(manifest.product_image_mode, work),
            logo=logo, brand_fonts=brand_fonts, asset_mode="data"))
