"""Brand revision -> LoadedBrand (colour set, logo path, curated fonts). Replaces the old clients/ loader.

The compiler and creatives package consume LoadedBrand exactly as before, so the rendering path does not change (ADR 0003 #1).
"""

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ..design.colors import ColorSet, resolve
from ..design.compiler import ResolvedFont, curated
from ..settings import InvalidMediaUri, Settings
from ..storage.brands import BrandNotFound, BrandRepository
from .models import FONT_ROLES, BrandColors, BrandFonts


class BrandError(Exception):
    """A stored brand cannot be used (missing file, invalid values)."""


class BrandNotAvailable(BrandError):
    """No such brand, or it is unfinished (draft) or retired."""


@dataclass(frozen=True)
class LoadedBrand:
    brand_id: str
    name: str
    colors: BrandColors
    logo_path: Path
    fonts: dict[str, ResolvedFont]  # role -> font; only roles the brand defines
    revision_id: str | None = None

    @property
    def logo_uri(self) -> str:
        return self.logo_path.as_uri()

    def color_set(self) -> ColorSet:
        return resolve(self.colors.core(), self.colors.overrides)

    def template_context(self) -> dict:
        return {"name": self.name, "colors": self.color_set().colors, "logo_uri": self.logo_uri}


def resolve_values(
    settings: Settings, *, brand_id: str, name: str, colors: dict, fonts: dict, logo_uri: str,
    revision_id: str | None = None,
) -> LoadedBrand:
    """Validate raw brand values (stored or unsaved) and resolve fonts and the logo file."""
    try:
        bc = BrandColors.model_validate(colors)
        resolve(bc.core(), bc.overrides)
        bf = BrandFonts.model_validate(fonts or {})
    except (ValidationError, ValueError) as exc:
        raise BrandError(f"Invalid brand values for '{name}': {exc}") from exc
    try:
        logo = settings.media_path(logo_uri)
    except InvalidMediaUri as exc:
        raise BrandError(f"Invalid logo location for '{name}'") from exc
    if not logo.is_file():
        raise BrandError(f"The logo file for '{name}' is missing ({logo_uri})")
    resolved = {role: curated(getattr(bf, role)) for role in FONT_ROLES if getattr(bf, role)}
    return LoadedBrand(brand_id, name, bc, logo, resolved, revision_id)


def load_brand(repo: BrandRepository, settings: Settings, brand_id: str) -> LoadedBrand:
    """The current revision of an active brand (generation and the builder preview always use this)."""
    try:
        brand = repo.get(brand_id)
    except BrandNotFound:
        raise BrandNotAvailable(f"Brand '{brand_id}' not found") from None
    if brand.status != "active" or brand.current_revision_id is None:
        state = "retired" if brand.status == "retired" else "not finished yet"
        raise BrandNotAvailable(f"Brand '{brand.name}' is {state}")
    rev = repo.get_revision(brand.current_revision_id)
    return resolve_values(settings, brand_id=brand.id, name=brand.name, colors=rev.colors, fonts=rev.fonts,
                          logo_uri=rev.logo_uri, revision_id=rev.id)
