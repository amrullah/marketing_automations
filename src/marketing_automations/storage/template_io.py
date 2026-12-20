"""Seed import and zip export/import of templates (ADR 0002 #8). The zip doubles as a backup."""

import io
import json
import zipfile
from pathlib import Path

from ..builder import contract
from ..builder.models import Manifest, TemplateSettings
from ..builder.seed import load_seed_parts
from ..settings import Settings
from .templates import CopyError, Template, TemplateNotFound, TemplateRepository, new_id

SEED_ID = "minimal_product"
FORMAT_VERSION = 1
_MAX_ZIP_BYTES = 30 * 1024 * 1024


class ImportError_(Exception):
    """The uploaded template file is not a valid export."""


def ensure_seed(repo: TemplateRepository) -> None:
    """Import the PoC template on first start. It is then edited like any other template."""
    if repo.exists(SEED_ID):
        return
    parts = load_seed_parts()
    manifest = Manifest.model_validate(parts["manifest"])
    tpl, _ = repo.create(
        template_id=SEED_ID, name=manifest.name, style=manifest.style, source="seed", status="draft",
        html=parts["html"], css=parts["css"], settings=parts["settings"], manifest=parts["manifest"],
        note="Seed template",
    )
    repo.publish(tpl.id)


def export_template(repo: TemplateRepository, settings: Settings, template_id: str) -> bytes:
    tpl, head = repo.get(template_id), repo.head(template_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        meta = {"format": FORMAT_VERSION, "name": tpl.name, "style": tpl.style}
        if tpl.brand_id:  # a brand copy keeps its links (ADR 0008 #7)
            meta |= {"brand_id": tpl.brand_id, "base_template_id": tpl.base_template_id,
                     "base_name": repo.notes()[tpl.id]["base_name"]}
        z.writestr("meta.json", json.dumps(meta, indent=2))
        z.writestr("template.html", head.html)
        z.writestr("template.css", head.css)
        z.writestr("settings.json", json.dumps(head.settings, indent=2))
        z.writestr("manifest.json", json.dumps(head.manifest, indent=2))
        if tpl.reference_image_uri:
            path = settings.media_path(tpl.reference_image_uri)
            if path.is_file():
                z.write(path, f"reference{path.suffix}")
    return buf.getvalue()


def import_template(repo: TemplateRepository, settings: Settings, data: bytes) -> Template:
    return import_template_with_message(repo, settings, data)[0]


def import_template_with_message(repo: TemplateRepository, settings: Settings, data: bytes) -> tuple[Template, str]:
    """Validate everything (it is untrusted input) and create a new draft template.

    A copy's zip recreates a copy when its brand and base exist here; otherwise it imports as a base
    template and the message says why (ADR 0008 #7).
    """
    if len(data) > _MAX_ZIP_BYTES:
        raise ImportError_("The file is too large")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in z.infolist()) > _MAX_ZIP_BYTES * 2:
            raise ImportError_("The file is too large when unpacked")
        meta = json.loads(z.read("meta.json"))
        html, css = z.read("template.html").decode("utf-8"), z.read("template.css").decode("utf-8")
        tsettings = TemplateSettings.model_validate(json.loads(z.read("settings.json")))
        manifest = Manifest.model_validate(json.loads(z.read("manifest.json")))
    except ImportError_:
        raise
    except Exception as exc:  # bad zip, missing member, bad JSON, failed validation
        raise ImportError_(f"Not a valid template file: {exc}") from exc
    if meta.get("format") != FORMAT_VERSION:
        raise ImportError_("Unsupported template file version")
    violations = contract.validate(html, css)
    if violations:
        raise ImportError_("The template breaks the design rules: " + "; ".join(str(v) for v in violations[:5]))

    links, message = {}, ""
    if meta.get("brand_id"):
        try:
            _, pub, _ = repo.copy_target(str(meta.get("base_template_id")), str(meta["brand_id"]))
            links = {"brand_id": meta["brand_id"], "base_template_id": meta["base_template_id"],
                     "base_revision_id": pub.id, "base_seen_revision_id": pub.id}
        except (CopyError, TemplateNotFound) as exc:
            message = f"{exc} Imported as a base template."
    tpl, _ = repo.create(
        name=str(meta.get("name") or manifest.name)[:80], style=manifest.style, source="import", html=html, css=css,
        settings=tsettings.model_dump(), manifest=manifest.model_dump(), note="Imported", **links,
    )
    ref = next((n for n in z.namelist() if n.startswith("reference.")), None)
    if ref and Path(ref).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        from ..ai.images import save_reference  # local import: keeps storage importable without Pillow work

        uri, thumb = save_reference(settings, tpl.id, z.read(ref))
        repo.set_reference(tpl.id, uri, thumb)
        tpl = repo.get(tpl.id)
    return tpl, message
