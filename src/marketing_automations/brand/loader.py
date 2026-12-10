import json
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ..builder import fonts as font_catalog
from ..builder.colors import ColorSet, resolve
from ..builder.compiler import FontFaceFile, ResolvedFont, curated
from .models import Brand, BrandFont

_CLIENT_ID = re.compile(r"^[a-z0-9_-]+$")
_FONT_FORMATS = {".ttf", ".otf", ".woff", ".woff2"}


class BrandError(Exception):
    """The client's brand configuration is missing or invalid."""


class ClientNotFound(BrandError):
    pass


@dataclass(frozen=True)
class LoadedBrand:
    client_id: str
    brand: Brand
    logo_path: Path
    fonts: dict[str, ResolvedFont]  # role -> font; only roles the brand defines

    @property
    def logo_uri(self) -> str:
        return self.logo_path.as_uri()

    def color_set(self) -> ColorSet:
        c = self.brand.colors
        return resolve(c.core(), c.overrides)

    def template_context(self) -> dict:
        return {"name": self.brand.name, "colors": self.color_set().colors, "logo_uri": self.logo_uri}


def list_brands(clients_dir: Path) -> list[tuple[str, str]]:
    """(client_id, display name) for every valid-looking client folder."""
    out = []
    if clients_dir.is_dir():
        for d in sorted(clients_dir.iterdir()):
            cfg = d / "brand.json"
            if _CLIENT_ID.match(d.name) and cfg.is_file():
                try:
                    out.append((d.name, json.loads(cfg.read_text(encoding="utf-8")).get("name", d.name)))
                except (OSError, json.JSONDecodeError):
                    out.append((d.name, d.name))
    return out


def load_brand(client_id: str, clients_dir: Path) -> LoadedBrand:
    if not _CLIENT_ID.match(client_id):
        raise ClientNotFound(f"Invalid client id '{client_id}'")
    client_dir = clients_dir / client_id
    config_path = client_dir / "brand.json"
    if not config_path.is_file():
        raise ClientNotFound(f"No brand.json for client '{client_id}'")

    try:
        brand = Brand.model_validate(json.loads(config_path.read_text(encoding="utf-8")))
        brand_colors = brand.colors
        resolve(brand_colors.core(), brand_colors.overrides)
    except (json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise BrandError(f"Invalid brand.json for '{client_id}': {exc}") from exc

    logo = _resolve(client_dir / "assets", brand.logo, "logo")

    fonts: dict[str, ResolvedFont] = {}
    for role in ("heading", "body"):
        font: BrandFont | None = getattr(brand.fonts, role)
        if font is None:
            continue
        if font.file is not None:
            path = _resolve(client_dir / "fonts", font.file, "font")
            if path.suffix.lower() not in _FONT_FORMATS:
                raise BrandError(f"Unsupported font type '{path.suffix}' for '{font.family}'")
            fonts[role] = ResolvedFont(font.family, font.fallback, (FontFaceFile(font.weight, path),))
        elif font.font_id is not None:
            try:
                fonts[role] = curated(font.font_id)
            except KeyError as exc:
                raise BrandError(f"The {role} font: {exc.args[0]}") from exc
    return LoadedBrand(client_id, brand, logo, fonts)


def _resolve(base: Path, relative: str, what: str) -> Path:
    path = (base / relative).resolve()
    if base.resolve() not in path.parents:
        raise BrandError(f"The {what} path '{relative}' escapes its folder")
    if not path.is_file():
        raise BrandError(f"The {what} file '{relative}' was not found in {base}")
    return path
