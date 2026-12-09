import json
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from .models import Brand, BrandFont

_CLIENT_ID = re.compile(r"^[a-z0-9_-]+$")
_FONT_FORMATS = {".ttf": "truetype", ".otf": "opentype", ".woff": "woff", ".woff2": "woff2"}


class BrandError(Exception):
    """The client's brand configuration is missing or invalid."""


class ClientNotFound(BrandError):
    pass


@dataclass(frozen=True)
class FontFace:
    family: str
    uri: str
    format: str
    weight: int


@dataclass(frozen=True)
class LoadedBrand:
    client_id: str
    brand: Brand
    logo_uri: str
    font_faces: list[FontFace]

    def template_context(self) -> dict:
        b = self.brand
        return {
            "name": b.name,
            "colors": b.colors.model_dump(),
            "logo_uri": self.logo_uri,
            "font_faces": self.font_faces,
            "heading_stack": _stack(b.fonts.heading),
            "body_stack": _stack(b.fonts.body),
            "heading_weight": b.fonts.heading.weight,
            "body_weight": b.fonts.body.weight,
        }


def _stack(font: BrandFont) -> str:
    return f'"{font.family}", {font.fallback}'


def load_brand(client_id: str, clients_dir: Path) -> LoadedBrand:
    if not _CLIENT_ID.match(client_id):
        raise ClientNotFound(f"Invalid client id '{client_id}'")
    client_dir = clients_dir / client_id
    config_path = client_dir / "brand.json"
    if not config_path.is_file():
        raise ClientNotFound(f"No brand.json for client '{client_id}'")

    try:
        brand = Brand.model_validate(json.loads(config_path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise BrandError(f"Invalid brand.json for '{client_id}': {exc}") from exc

    logo = _resolve(client_dir / "assets", brand.logo, "logo")

    faces: list[FontFace] = []
    for font in (brand.fonts.heading, brand.fonts.body):
        if font.file is None:
            continue
        path = _resolve(client_dir / "fonts", font.file, "font")
        fmt = _FONT_FORMATS.get(path.suffix.lower())
        if fmt is None:
            raise BrandError(f"Unsupported font type '{path.suffix}' for '{font.family}'")
        faces.append(FontFace(font.family, path.as_uri(), fmt, font.weight))

    return LoadedBrand(client_id, brand, logo.as_uri(), faces)


def _resolve(base: Path, relative: str, what: str) -> Path:
    path = (base / relative).resolve()
    if base.resolve() not in path.parents:
        raise BrandError(f"The {what} path '{relative}' escapes its folder")
    if not path.is_file():
        raise BrandError(f"The {what} file '{relative}' was not found in {base}")
    return path
