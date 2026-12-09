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
    def runs_dir(self) -> Path:
        return self.resolved_data_dir / "runs"

    @property
    def db_path(self) -> Path:
        return self.resolved_data_dir / "runs.db"
