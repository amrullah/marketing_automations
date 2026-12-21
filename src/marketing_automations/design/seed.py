"""The PoC template converted to the contract, committed as a seed and imported on first start."""

import json
from pathlib import Path

SEEDS_DIR = Path(__file__).resolve().parent.parent / "seeds"


def load_seed_parts(name: str = "minimal_product") -> dict:
    d = SEEDS_DIR / name
    return {
        "html": (d / "template.html").read_text(encoding="utf-8"),
        "css": (d / "template.css").read_text(encoding="utf-8"),
        "settings": json.loads((d / "settings.json").read_text(encoding="utf-8")),
        "manifest": json.loads((d / "manifest.json").read_text(encoding="utf-8")),
    }
