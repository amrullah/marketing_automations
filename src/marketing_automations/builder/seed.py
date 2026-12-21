"""Moved to design/seed.py; re-exported so existing imports keep working."""

from ..design.seed import (
    SEEDS_DIR,
    load_seed_parts,
)

__all__ = [
    "SEEDS_DIR",
    "load_seed_parts",
]
