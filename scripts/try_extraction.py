"""See what colour extraction picks for your own images, to tune the knobs in brand/extract.py (ADR 0003 open points).

    uv run python scripts/try_extraction.py <folder with images> [report.html] [--merge 10] [--min-area 0.005] ...

Writes one local HTML page: each image with its swatches and suggested roles ("guess" = not found in the image).
Nothing is uploaded, stored in the app, or sent to any AI. Try different values, compare, then change the defaults
in `Tuning` (src/marketing_automations/brand/extract.py).
"""

import argparse
import base64
import html
import sys
from pathlib import Path

from marketing_automations.brand.extract import TUNING, ExtractionError, Tuning, extract
from marketing_automations.brand.media import display_copy

_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("out", type=Path, nargs="?", default=Path("extraction-report.html"))
    ap.add_argument("--merge", type=float, default=TUNING.merge_delta_e, help="ΔE below which colours are merged")
    ap.add_argument("--min-area", type=float, default=TUNING.min_area, help="drop swatches smaller than this share")
    ap.add_argument("--neutral", type=float, default=TUNING.neutral_chroma, help="chroma below this = grey")
    ap.add_argument("--hue-gap", type=float, default=TUNING.accent_hue_gap, help="accent hue distance (degrees)")
    ap.add_argument("--colors", type=int, default=TUNING.colors, help="clusters before merging")
    ap.add_argument("--octree", action="store_true", help="use FASTOCTREE instead of MEDIANCUT")
    a = ap.parse_args()

    from PIL import Image
    t = Tuning(colors=a.colors, merge_delta_e=a.merge, min_area=a.min_area, neutral_chroma=a.neutral,
               accent_hue_gap=a.hue_gap,
               method=Image.Quantize.FASTOCTREE if a.octree else Image.Quantize.MEDIANCUT)
    images = sorted(p for p in a.folder.iterdir() if p.suffix.lower() in _EXT)
    if not images:
        sys.exit(f"No JPEG/PNG/WEBP images in {a.folder}")

    rows = []
    for p in images:
        data = p.read_bytes()
        try:
            r = extract(data, t=t)
        except ExtractionError as exc:
            rows.append(f"<tr><td>{html.escape(p.name)}</td><td colspan=2 class=err>{html.escape(str(exc))}</td></tr>")
            continue
        thumb = base64.b64encode(display_copy(data)).decode()
        sw = "".join(f'<span class=sw style="background:{s["hex"]}" title="{s["hex"]}"></span>'
                     f'<small>{s["hex"]} {s["area"] * 100:.1f}%</small> ' for s in r["swatches"])
        roles = "".join(
            f'<div><span class=sw style="background:{v["hex"]}"></span> <b>{k}</b> {v["hex"]}'
            f'{" <em>(" + v["source"] + ")</em>" if v["source"] != "image" else ""}</div>' for k, v in r["roles"].items())
        rows.append(f'<tr><td><img src="data:image/png;base64,{thumb}"><br>{html.escape(p.name)}</td>'
                    f"<td>{sw}</td><td>{roles}</td></tr>")
        print(f"{p.name}: " + ", ".join(f"{k}={v['hex']}" for k, v in r["roles"].items()))

    a.out.write_text(f"""<!doctype html><meta charset=utf-8><title>Extraction report</title>
<style>body{{font:14px system-ui;margin:20px}}td{{vertical-align:top;padding:8px;border-bottom:1px solid #ddd}}
img{{max-width:320px;max-height:320px}}.sw{{display:inline-block;width:22px;height:22px;border:1px solid #0002;
vertical-align:middle;border-radius:4px}}em{{color:#8a5a00}}.err{{color:#b3261e}}</style>
<h1>Colour extraction report</h1><p>{html.escape(str(t))}</p>
<table><tr><th>Image</th><th>Swatches (by area)</th><th>Suggested roles</th></tr>{"".join(rows)}</table>""",
                     encoding="utf-8")
    print(f"\nReport: {a.out.resolve()}")


if __name__ == "__main__":
    main()
