"""Download the curated OFL fonts (Fontsource, latin subset, woff2) and write fonts/catalog.json.

Run once:  uv run python scripts/fetch_fonts.py
The woff2 files and catalog are committed, so this is only needed to refresh or extend the list.
"""

import json
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/marketing_automations/fonts"
CDN = "https://cdn.jsdelivr.net/npm/@fontsource/{id}/files/{id}-latin-{w}-normal.woff2"

FAMILIES = {
    "sans": {
        "inter": "Inter", "poppins": "Poppins", "montserrat": "Montserrat", "open-sans": "Open Sans",
        "lato": "Lato", "roboto": "Roboto", "work-sans": "Work Sans", "dm-sans": "DM Sans",
        "nunito": "Nunito", "raleway": "Raleway", "manrope": "Manrope", "outfit": "Outfit",
    },
    "serif": {
        "playfair-display": "Playfair Display", "lora": "Lora", "merriweather": "Merriweather",
        "cormorant-garamond": "Cormorant Garamond", "dm-serif-display": "DM Serif Display",
        "libre-baskerville": "Libre Baskerville", "eb-garamond": "EB Garamond", "crimson-text": "Crimson Text",
    },
    "script": {
        "pacifico": "Pacifico", "dancing-script": "Dancing Script", "great-vibes": "Great Vibes",
        "caveat": "Caveat", "satisfy": "Satisfy", "sacramento": "Sacramento",
    },
    "display": {
        "bebas-neue": "Bebas Neue", "oswald": "Oswald", "anton": "Anton", "abril-fatface": "Abril Fatface",
        "archivo-black": "Archivo Black", "lobster": "Lobster", "fredoka": "Fredoka", "righteous": "Righteous",
    },
}
FALLBACK = {"sans": "sans-serif", "serif": "serif", "script": "cursive", "display": "sans-serif"}


def fetch(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    catalog = []
    for category, fams in FAMILIES.items():
        for fid, name in fams.items():
            weights = []
            for w in (400, 700):
                data = fetch(CDN.format(id=fid, w=w))
                if data:
                    (OUT / f"{fid}-{w}.woff2").write_bytes(data)
                    weights.append(w)
            if not weights:
                print("SKIPPED (no files):", fid)
                continue
            catalog.append({"id": fid, "family": name, "category": category, "weights": weights,
                            "fallback": FALLBACK[category]})
            print("ok", fid, weights)
    (OUT / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
