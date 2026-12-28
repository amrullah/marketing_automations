"""Record a ~1 minute product demo: brand kit -> template -> generate, with on-screen captions.

    uv run python scripts/demo_video.py                 # fake AI: free, instant, canned AI answers
    uv run python scripts/demo_video.py --real-ai       # real Claude calls: costs money, real AI output
    uv run python scripts/demo_video.py --assets my/    # use your own client.jpg, logo.png, product.png

The app runs in this process on a fresh temporary data folder, so your own brands and templates are never
touched. Playwright drives the browser and records it. Captions and a visible cursor are drawn into the
page, so they are part of the recording. Waits (AI calls, rendering, the stress test) are recorded, then
played faster by ffmpeg. Output: data/demo/demo.mp4 (plus raw.webm and timeline.json).
"""

import argparse
import io
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))  # for tests.fakes

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import Locator, Page, expect, sync_playwright

VIEWPORT = {"width": 1600, "height": 900}
BRAND, TEMPLATE = "Acme Coffee", "Morning Roast"
COPY = {"headline": "Fresh roast, every morning", "offer": "20% off your first bag", "cta": "Order now"}
HEADING_FONT = "DM Serif Display"  # changed with the builder controls
PROMPT = "A warm, premium coffee ad: the bag centred on a soft background, a bold headline on top and a clear button."
# PROMPT = " A textured ivory plaster wall with soft natural window light, gentle shadow gradient, warm neutral palette, quiet luxury mood, vast clean space for typography, editorial interior photography, no text, no logos."

# The critique the fake AI returns (the real AI writes its own).
FAKE_CRITIQUE = {"items": [
    {"key": "hook", "verdict": "needs_work", "suggestions": [{"field": "headline", "suggested": "Your morning, freshly roasted"}],
     "why": "The headline describes the product but gives no reason to stop scrolling. Lead with the feeling."},
    {"key": "cta", "verdict": "fine", "suggestions": [], "why": "“Order now” is short, clear and fits the offer."},
    {"key": "visual_style", "verdict": "fine", "suggestions": [],
     "why": "Warm brand colours and a centred bag feel premium."},
    {"key": "text_amount", "verdict": "fine", "suggestions": [], "why": "Three short lines: easy to read on a phone."},
    {"key": "pushiness", "verdict": "fine", "suggestions": [], "why": "The offer is visible without shouting."},
]}

# Captions and a visible cursor, drawn into every page the browser opens.
OVERLAY_JS = r"""
(() => {
  const css = `
    #demo-cap { position: fixed; left: 50%; bottom: 34px; transform: translateX(-50%); z-index: 2147483647;
      background: rgba(15, 23, 42, .93); color: #fff; padding: 14px 28px; border-radius: 14px; max-width: 78vw;
      font: 600 26px/1.35 -apple-system, "Segoe UI", system-ui, sans-serif; text-align: center;
      box-shadow: 0 10px 30px rgba(0, 0, 0, .25); pointer-events: none; transition: opacity .25s; }
    #demo-cap small { display: block; margin-top: 4px; font-weight: 400; font-size: 18px; opacity: .8; }
    #demo-cap.hidden { opacity: 0; }
    #demo-cur { position: fixed; z-index: 2147483647; width: 22px; height: 22px; border-radius: 50%;
      background: rgba(239, 68, 68, .3); border: 2px solid rgba(239, 68, 68, .9); pointer-events: none;
      transform: translate(-50%, -50%); transition: width .12s, height .12s, background .12s; }
    #demo-cur.down { width: 34px; height: 34px; background: rgba(239, 68, 68, .55); }
    #demo-title { position: fixed; inset: 0; z-index: 2147483646; display: flex; flex-direction: column;
      align-items: center; justify-content: center; gap: 18px; background: #0f172a; color: #fff;
      font: 700 60px/1.15 -apple-system, "Segoe UI", system-ui, sans-serif; text-align: center; transition: opacity .6s; }
    #demo-title small { font-weight: 400; font-size: 28px; opacity: .8; max-width: 70vw; }
    #demo-title.hidden { opacity: 0; pointer-events: none; }`;
  const store = (k, v) => sessionStorage.setItem(k, JSON.stringify(v));
  const load = (k) => JSON.parse(sessionStorage.getItem(k) || "null");
  function el(id) {
    let e = document.getElementById(id);
    if (!e) { e = document.createElement("div"); e.id = id; document.body.appendChild(e); }
    return e;
  }
  function setup() {
    const style = document.createElement("style"); style.textContent = css; document.head.appendChild(style);
    const cur = el("demo-cur"), at = load("demoCur") || [-50, -50];
    cur.style.left = at[0] + "px"; cur.style.top = at[1] + "px";
    const cap = load("demoCap"); window.__demoCaption(cap && cap[0], cap && cap[1]);
  }
  window.__demoCaption = (text, sub) => {
    const cap = el("demo-cap");
    cap.className = text ? "" : "hidden";
    cap.innerHTML = text ? text + (sub ? `<small>${sub}</small>` : "") : "";
    store("demoCap", text ? [text, sub] : null);
  };
  window.__demoTitle = (title, sub) => {
    const t = el("demo-title");
    if (title) { t.innerHTML = title + (sub ? `<small>${sub}</small>` : ""); t.className = ""; }
    else t.className = "hidden";
  };
  addEventListener("mousemove", (e) => {
    const cur = document.getElementById("demo-cur"); if (!cur) return;
    cur.style.left = e.clientX + "px"; cur.style.top = e.clientY + "px"; store("demoCur", [e.clientX, e.clientY]);
  }, true);
  addEventListener("mousedown", () => document.getElementById("demo-cur")?.classList.add("down"), true);
  addEventListener("mouseup", () => document.getElementById("demo-cur")?.classList.remove("down"), true);
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", setup); else setup();
})();
"""


# ---------------------------------------------------------------- timeline: which stretches get sped up
class Timeline:
    def __init__(self, speed: float):
        self.speed, self.t0, self.begin, self.fast = speed, 0.0, 0.0, []

    def start(self) -> None:
        self.t0 = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self.t0

    @contextmanager
    def sped_up(self):
        start = self.now()
        yield
        if self.now() - start > 0.3:  # nothing to gain on near-instant waits (e.g. the fake AI)
            self.fast.append((start, self.now()))

    def segments(self, end: float) -> list[tuple[float, float, float]]:
        out, cur = [], self.begin
        for a, b in self.fast:
            if a > cur:
                out.append((cur, a, 1.0))
            out.append((a, b, self.speed))
            cur = b
        if end > cur:
            out.append((cur, end, 1.0))
        return out


# ---------------------------------------------------------------- page helpers
def caption(page: Page, text: str | None, sub: str | None = None) -> None:
    page.evaluate("([t, s]) => window.__demoCaption(t, s)", [text, sub])


def beat(page: Page, seconds: float) -> None:
    page.wait_for_timeout(seconds * 1000)


def show(page: Page, loc: Locator) -> None:
    """Scroll smoothly so the element is in the middle of the screen."""
    loc.evaluate("e => e.scrollIntoView({behavior: 'smooth', block: 'center'})")
    beat(page, 0.6)


def point_at(page: Page, loc: Locator) -> tuple[float, float]:
    show(page, loc)
    b = loc.bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y, steps=20)
    beat(page, 0.25)
    return x, y


def click(page: Page, loc: Locator) -> None:
    point_at(page, loc)
    loc.click()


def type_into(page: Page, loc: Locator, text: str) -> None:
    click(page, loc)
    loc.fill("")
    loc.press_sequentially(text, delay=35)


def upload(page: Page, loc: Locator, file: Path) -> None:
    point_at(page, loc)
    loc.set_input_files(file)


# ---------------------------------------------------------------- the story
def record(page: Page, base: str, assets: dict[str, Path], tl: Timeline, real_ai: bool) -> None:
    t = page.get_by_test_id
    ai_wait = 180_000 if real_ai else 20_000

    page.goto(base + "/brands")
    page.evaluate("([a, b]) => window.__demoTitle(a, b)",
                  ["Marketing Automations", "From a client's brand to a ready-to-post ad, in minutes"])
    page.mouse.move(800, 450)
    tl.begin = tl.now()
    beat(page, 3)
    page.evaluate("window.__demoTitle(null)")
    beat(page, 0.6)

    # 1. Brand kit
    caption(page, "1 · Set up a client from one of their images",
            "Colours are pulled out automatically: no AI, free")
    form = page.locator("form.panel", has_text="New brand")
    type_into(page, form.get_by_placeholder("e.g. Pinespin"), BRAND)
    upload(page, form.locator("input[type=file]"), assets["client"])
    with tl.sped_up():
        click(page, form.get_by_role("button", name="Create brand"))
        t("logo-input").wait_for()
    beat(page, 2.5)

    caption(page, "Add the logo and remove its background in one click")
    upload(page, t("logo-input"), assets["logo"])
    t("cleanup-image").wait_for()
    beat(page, 1)
    with tl.sped_up():
        click(page, t("cleanup-remove"))
        expect(t("cleanup-preview")).not_to_have_count(0, timeout=60_000)
    beat(page, 1.5)
    click(page, t("cleanup-use"))
    expect(t("cleanup-dialog")).to_have_count(0)
    click(page, page.get_by_role("button", name="Save brand"))
    page.get_by_text("Saved. The brand is now available").wait_for()
    beat(page, 1)

    # 2. Template Builder
    page.goto(base + "/builder")
    caption(page, "2 · Describe a template and Claude drafts it",
            "Every AI draft is checked against the template contract")
    type_into(page, page.locator("form.panel textarea"), PROMPT)
    type_into(page, page.get_by_label("Name (optional)"), TEMPLATE)
    click(page, page.get_by_role("button", name="Create first draft"))
    if real_ai:  # the fake AI answers instantly, so there is nothing to wait for
        caption(page, "⏩ Claude is designing the template", f"sped up {tl.speed:g}×")
    with tl.sped_up():
        page.get_by_role("button", name="Keep this one").wait_for(timeout=ai_wait)
    click(page, page.get_by_role("button", name="Keep this one"))
    with tl.sped_up():
        page.wait_for_url("**/builder#/t/*")
        t("overlay-headline").wait_for()
    palette = page.locator("select", has=page.locator("option", has_text="Preset palettes"))
    if palette.locator("option", has_text=f"Brand: {BRAND}").count():
        click(page, palette)
        palette.select_option(label=f"Brand: {BRAND}")
    beat(page, 1.5)

    caption(page, "Fine-tune with controls, by dragging, or by chatting with the AI")
    font = page.get_by_label("Heading font").first
    click(page, font)
    font.select_option(label=HEADING_FONT)
    beat(page, 2)

    caption(page, "Saving runs a stress test", "short, long and maximum-length text must all fit")
    save = t("save-button")
    expect(save).to_be_enabled()
    with tl.sped_up():
        click(page, save)
        page.get_by_text("Text-length stress test").wait_for(timeout=120_000)
    anyway = page.get_by_role("button", name="Save anyway")
    if anyway.count():  # a real AI draft can overflow; the demo publishes it anyway
        with tl.sped_up():
            click(page, anyway)
            expect(anyway).to_have_count(0, timeout=120_000)
    show(page, page.get_by_text("Text-length stress test"))
    beat(page, 2)

    # 3. Generate
    page.goto(base + "/")
    caption(page, "3 · Write the copy and watch the live preview",
            "Word-count checks warn but never block")
    click(page, t("brand-select"))
    t("brand-select").select_option(label=BRAND)
    click(page, t("template-select"))
    t("template-select").select_option(label=TEMPLATE)
    t("field-headline").wait_for()
    for field in page.locator("[data-testid^=field-]").all():
        key = field.get_attribute("data-testid").removeprefix("field-")
        if field.is_visible() and key in COPY:
            type_into(page, field, COPY[key])
    if t("product-image-input").count():
        upload(page, t("product-image-input"), assets["product"])
        t("cleanup-image").wait_for()
        beat(page, 0.8)
        click(page, t("cleanup-use"))
        expect(t("cleanup-dialog")).to_have_count(0)
    beat(page, 2)

    caption(page, "Ask Claude to critique it, then apply a suggestion",
            "Applied suggestions are one undo step")
    click(page, t("critique-button"))
    with tl.sped_up():
        t("critique-cost").wait_for(timeout=ai_wait)
    beat(page, 2)
    apply = page.locator("[data-testid^=apply-]:not([data-testid=apply-all])")
    if apply.count():
        click(page, apply.first)
        beat(page, 2)

    caption(page, "4 · Generate: no AI here, just render and check",
            "The same input always gives the same image")
    with tl.sped_up():
        click(page, t("generate-button"))
        t("result").wait_for(timeout=120_000)
    show(page, t("result"))
    caption(page, "Ready to post: a 1080 × 1350 PNG")
    beat(page, 3.5)

    caption(page, None)
    page.evaluate("([a, b]) => window.__demoTitle(a, b)",
                  ["Marketing Automations",
                   "Brand kits · AI-drafted templates · Live preview and critique · Deterministic rendering"])
    beat(page, 3.5)


# ---------------------------------------------------------------- assets (placeholders unless --assets)
def _font(size: int):
    return ImageFont.load_default(size=size)


def make_assets(folder: Path, given: Path | None) -> dict[str, Path]:
    names = {"client": "client.jpg", "logo": "logo.png", "product": "product.png"}
    out = {}
    for key, name in names.items():
        found = given and next(iter(sorted(given.glob(Path(name).stem + ".*"))), None)
        if found:
            out[key] = found
            continue
        path = folder / name
        if key == "client":  # a "past ad" with a clear palette
            img = Image.new("RGB", (1080, 1350), "#f4ead8")
            d = ImageDraw.Draw(img)
            d.rectangle((0, 0, 1080, 420), fill="#4a2c1d")
            d.ellipse((620, 560, 1000, 940), fill="#e07a2f")
            d.text((80, 140), "ACME COFFEE", font=_font(96), fill="#f4ead8")
            d.text((80, 1060), "Roasted this week", font=_font(64), fill="#4a2c1d")
            d.rounded_rectangle((80, 1180, 460, 1270), radius=45, fill="#2f6b4f")
            img.save(path, "JPEG", quality=92)
        elif key == "logo":  # dark mark and wordmark on white, for background removal
            img = Image.new("RGB", (900, 300), "white")
            d = ImageDraw.Draw(img)
            d.ellipse((40, 50, 240, 250), fill="#4a2c1d")
            d.ellipse((110, 90, 170, 210), fill="#e07a2f")
            d.text((280, 95), "ACME COFFEE", font=_font(92), fill="#4a2c1d")
            img.save(path, "PNG")
        else:  # a coffee bag on a transparent background
            img = Image.new("RGBA", (800, 1000), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((150, 120, 650, 940), radius=50, fill="#4a2c1d")
            d.rectangle((150, 120, 650, 200), fill="#3a2216")
            d.rounded_rectangle((210, 420, 590, 760), radius=30, fill="#f4ead8")
            d.text((260, 500), "ACME", font=_font(96), fill="#4a2c1d")
            d.text((265, 640), "House blend", font=_font(44), fill="#e07a2f")
            buf = io.BytesIO()
            img.save(buf, "PNG")
            path.write_bytes(buf.getvalue())
        out[key] = path
    return out


# ---------------------------------------------------------------- server and video
def serve(settings, real_ai: bool) -> str:
    import uvicorn

    from marketing_automations.api.app import create_app
    from marketing_automations.cleanup.local import model_file

    if real_ai:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
        # The real background removal model when it is installed; otherwise the simple white-to-transparent one.
        app = create_app(settings, removers=None if model_file() else _fake_removers())
        if not app.state.builder.ai_configured():
            sys.exit("No AI credentials found. Put ANTHROPIC_API_KEY in .env or run `ant auth login`.")
    else:
        from tests.fakes import FakeBackend, good_answer

        backend = FakeBackend(good_answer(name=TEMPLATE), FAKE_CRITIQUE)
        app = create_app(settings, backend=backend, removers=_fake_removers())
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}"


def _fake_removers():
    """Turns near-white pixels transparent: right for logos on white, and needs no model or network."""
    from tests.fakes import FakeRemover

    return [FakeRemover()]


def encode(raw: Path, out: Path, segments: list[tuple[float, float, float]]) -> None:
    parts, labels = [], []
    for i, (a, b, speed) in enumerate(segments):
        parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{speed:g}[v{i}]")
        labels.append(f"[v{i}]")
    graph = ";".join(parts) + f";{''.join(labels)}concat=n={len(labels)}:v=1:a=0[out]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex", graph, "-map", "[out]",
                    "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
                    str(out)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--real-ai", action="store_true", help="use real Claude calls (costs money)")
    ap.add_argument("--assets", type=Path, help="folder with client.*, logo.*, product.* to use instead of placeholders")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "data" / "demo", help="output folder (default data/demo)")
    ap.add_argument("--speed", type=float, default=8, help="how much faster waits are played (default 8)")
    ap.add_argument("--headed", action="store_true", help="show the browser while recording")
    args = ap.parse_args()

    from marketing_automations.settings import Settings

    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="demo-") as tmp:
        tmp = Path(tmp)
        assets = make_assets(tmp, args.assets)
        base = serve(Settings(root=REPO_ROOT, data_dir=tmp / "data"), args.real_ai)
        tl = Timeline(args.speed)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not args.headed)
            context = browser.new_context(viewport=VIEWPORT, record_video_dir=str(tmp / "video"),
                                          record_video_size=VIEWPORT)
            context.add_init_script(OVERLAY_JS)
            page = context.new_page()
            tl.start()
            page.set_default_timeout(20_000)
            try:
                record(page, base, assets, tl, args.real_ai)
            except Exception:
                page.screenshot(path=str(args.out / "failed.png"))
                print(f"Recording stopped. Screenshot of the page: {args.out / 'failed.png'}", file=sys.stderr)
                raise
            finally:
                end = tl.now()
                context.close()
                raw = args.out / "raw.webm"
                shutil.move(page.video.path(), raw)
                browser.close()

    segments = tl.segments(end)
    (args.out / "timeline.json").write_text(json.dumps({"segments": segments}, indent=1))
    if not shutil.which("ffmpeg"):
        print(f"ffmpeg not found: the uncut recording is {raw}. Install it with `brew install ffmpeg`.")
        return
    mp4 = args.out / "demo.mp4"
    encode(raw, mp4, segments)
    length = sum((b - a) / s for a, b, s in segments)
    print(f"Done: {mp4} ({length:.0f} s; recorded {end - tl.begin:.0f} s)")


if __name__ == "__main__":
    main()
