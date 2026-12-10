"""Filesystem locations used by the app. Overridable so tests can use temp dirs."""

import os
from dataclasses import dataclass
from pathlib import Path


def _default_root() -> Path:
    env = os.environ.get("MARKETING_AUTOMATIONS_ROOT")
    if env:
        return Path(env).resolve()
    # src/marketing_automations/settings.py -> repo root
    return Path(__file__).resolve().parents[2]


class InvalidMediaUri(ValueError):
    pass


def _check_media_uri(uri: str) -> None:
    if not uri or uri.startswith(("/", "\\")) or "://" in uri or ":" in uri.split("/")[0]:
        raise InvalidMediaUri(f"Media URI must be relative: {uri!r}")
    if ".." in uri.replace("\\", "/").split("/"):
        raise InvalidMediaUri(f"Media URI must not contain '..': {uri!r}")


@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path | None = None

    @classmethod
    def default(cls) -> "Settings":
        return cls(root=_default_root())

    @property
    def clients_dir(self) -> Path:
        return self.root / "clients"

    @property
    def templates_dir(self) -> Path:
        return self.root / "templates"

    @property
    def resolved_data_dir(self) -> Path:
        return self.data_dir or (self.root / "data")

    @property
    def media_root(self) -> Path:
        """Base directory for every stored file. The DB only holds URIs relative to this."""
        env = os.environ.get("MARKETING_AUTOMATIONS_MEDIA_ROOT")
        if self.data_dir is None and env:
            return Path(env).resolve()
        return self.resolved_data_dir

    @property
    def prices_path(self) -> Path:
        return self.root / "prices.toml"

    def media_path(self, uri: str) -> Path:
        """Filesystem path for a media-relative URI. Rejects anything leaving media_root."""
        _check_media_uri(uri)
        return self.media_root / uri

    def media_file_url(self, uri: str) -> str:
        """file:// URL (for Playwright) derived from the filesystem path."""
        return self.media_path(uri).resolve().as_uri()

    def media_url(self, uri: str) -> str:
        """URL the browser uses; served by FastAPI from media_root."""
        _check_media_uri(uri)
        return f"/media/{uri}"

    @property
    def runs_dir(self) -> Path:
        return self.resolved_data_dir / "runs"

    @property
    def db_path(self) -> Path:
        return self.resolved_data_dir / "runs.db"
