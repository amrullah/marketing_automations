"""Authoritative checks in Playwright (ADR 0002 #7): text-length stress test + contrast across palettes."""

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..rendering.renderer import Renderer, RenderError
from ..rendering.validation import validate_render
from ..design.colors import PRESET_PALETTES, preset
from ..design.compiler import CompileInput, compile_document
from ..design.models import CANVAS_SIZE, Manifest, TemplateSettings
from ..design.samples import sample_product, sample_values

TEXT_MODES = ("short", "long", "max")


@dataclass
class Shot:
    label: str
    png: Path


@dataclass
class StressResult:
    fit_issues: list[str] = field(default_factory=list)
    contrast_warnings: list[str] = field(default_factory=list)
    contrast_unknown: list[str] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """Save rule: every fit check must pass. Contrast only warns."""
        return not self.fit_issues


def run_stress_test(
    *, html: str, css: str, settings: TemplateSettings, manifest: Manifest, work_dir: Path | None = None
) -> StressResult:
    """Render short/long/max text (light palette) and the long text on the other palettes."""
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="stress-"))
    work.mkdir(parents=True, exist_ok=True)
    product = sample_product(manifest.product_image_mode, work)
    result = StressResult()

    jobs = [("light", m) for m in TEXT_MODES] + [(p, "long") for p in PRESET_PALETTES if p != "light"]
    with Renderer() as renderer:
        for palette, mode in jobs:
            label = f"{palette} / {mode} text"
            slug = f"{palette}_{mode}"
            html_doc = compile_document(
                CompileInput(
                    html=html, css=css, settings=settings, values=sample_values(manifest, settings, mode),
                    colors=preset(palette), product_image=product,
                )
            )
            html_path, png_path = work / f"{slug}.html", work / f"{slug}.png"
            html_path.write_text(html_doc, encoding="utf-8")
            try:
                report = renderer.render(html_path, png_path, CANVAS_SIZE, contrast=True)
            except RenderError as exc:
                result.fit_issues.append(f"[{label}] {exc}")
                continue
            result.shots.append(Shot(label, png_path))
            # Fit/image/font problems depend on text and fonts, not palette; report them once per render.
            result.fit_issues += [f"[{label}] {i}" for i in validate_render(report, png_path, CANVAS_SIZE)]
            for c in report.contrast:
                msg = f"[{palette}] '{c['name']}' contrast {c['ratio']} (needs {c['required']})"
                if c["status"] == "low" and msg not in result.contrast_warnings:
                    result.contrast_warnings.append(msg)
                elif c["status"] == "unknown":
                    note = f"[{palette}] '{c['name']}' sits over an image or gradient; contrast can't be checked"
                    if note not in result.contrast_unknown:
                        result.contrast_unknown.append(note)
    return result
