"""Acceptance tests (Playwright): the image cleanup view at every upload place (spec image-cleanup, ADR 0010).

Elements are found by data-testid:
  logo-input · product-image-input · sample-image-input · ref-upload-input · ref-new-file
  cleanup-dialog · cleanup-image · cleanup-position · cleanup-message · cleanup-working
  cleanup-crop · cleanup-apply-crop · cleanup-cancel-crop · cleanup-stage
  cleanup-remove · cleanup-method · cleanup-note · cleanup-preview (one per background)
  cleanup-undo · cleanup-cancel · cleanup-use · cleanup-skip-all · cleanup-close
"""

import base64
import io
import random
from contextlib import contextmanager

import httpx
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

from tests.fakes import FakeRemover, good_answer

RED = (150, 20, 20)


def picture(size=(400, 200), fmt="JPEG", color=RED, name="acme.jpg", noise=False):
    """A dark rectangle on a white box; `noise` makes the rectangle hard to compress."""
    w, h = size
    img = Image.new("RGB", size, "white")
    box = (w // 4, h // 4, w * 3 // 4, h * 3 // 4)
    ImageDraw.Draw(img).rectangle(box, fill=color)
    if noise:
        bw, bh = box[2] - box[0], box[3] - box[1]
        img.paste(Image.frombytes("RGB", (bw, bh), random.Random(1).randbytes(bw * bh * 3)).point(lambda v: v * 200 // 255), box[:2])
    buf = io.BytesIO()
    img.save(buf, fmt, **({"quality": 95} if fmt == "JPEG" else {}))
    return {"name": name, "mimeType": f"image/{fmt.lower()}", "buffer": buf.getvalue()}


def stored(settings, folder, pattern="*"):
    return sorted(p for p in (settings.media_root / folder).rglob(pattern) if p.is_file())


def opened(path):
    img = Image.open(path)
    img.load()
    return img


@contextmanager
def browser_page(**context):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(**{"viewport": {"width": 1400, "height": 1000}, **context}).new_page()
        page.set_default_timeout(10_000)
        yield page
        browser.close()


def t(page, name):
    return page.get_by_test_id(name)


def size_of(page):
    """The real pixel size of the image the view is working on."""
    return tuple(t(page, "cleanup-image").evaluate("e => [Number(e.dataset.width), Number(e.dataset.height)]"))


def draw(page, x0, y0, x1, y1):
    """Draw a crop box on the stage. Coordinates are fractions of the image; start outside the initial box."""
    b = t(page, "cleanup-stage").bounding_box()
    at = lambda x, y: (b["x"] + b["width"] * x, b["y"] + b["height"] * y)  # noqa: E731
    page.mouse.move(*at(x0, y0))
    page.mouse.down()
    page.mouse.move(*at((x0 + x1) / 2, (y0 + y1) / 2), steps=4)
    page.mouse.move(*at(x1, y1), steps=4)
    page.mouse.up()


def start_crop(page):
    t(page, "cleanup-crop").click()
    page.wait_for_function("document.querySelector('cropper-selection')?.width > 0")


def crop(page, *box):
    start_crop(page)
    draw(page, *box)
    t(page, "cleanup-apply-crop").click()
    expect(t(page, "cleanup-apply-crop")).to_have_count(0)


def remove(page):
    t(page, "cleanup-remove").click()
    expect(t(page, "cleanup-preview")).not_to_have_count(0)


def use(page):
    t(page, "cleanup-use").click()
    expect(t(page, "cleanup-dialog")).to_have_count(0)


def near(actual, expected, tolerance=8):
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True))


def open_generate(page, base):
    page.goto(base + "/")
    t(page, "brand-select").select_option("pinespin")
    t(page, "template-select").select_option("minimal_product")


def pick_product(page, base, file):
    open_generate(page, base)
    t(page, "product-image-input").set_input_files(file)
    t(page, "cleanup-image").wait_for()


def wait_for_preview_of(page, path):
    page.wait_for_function(
        "d => document.querySelector('[data-testid=preview-frame]').srcdoc.includes(d)",
        arg=base64.b64encode(path.read_bytes()).decode())


# 1. Brand Kit, add and edit: crop and remove before saving; the brand preview and the saved brand have the cleaned logo.
def test_logo_is_cleaned_when_adding_and_when_editing_a_brand(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        page.goto(base + "/brands")
        page.get_by_placeholder("e.g. Pinespin").fill("Acme")
        page.get_by_role("button", name="Create brand").click()
        t(page, "logo-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        crop(page, 0.02, 0.02, 0.9, 0.9)
        remove(page)
        use(page)
        page.get_by_role("button", name="Save brand").click()
        page.get_by_text("Saved. The brand is now available").wait_for()
        bid = page.url.rsplit("/", 1)[-1]
        first = httpx.get(f"{base}/api/brands/{bid}").json()["current"]["logo_uri"]
        logo = opened(settings.media_path(first))
        assert near(logo.size, (352, 176)) and logo.getpixel((3, 3))[3] == 0
        page.wait_for_function(
            "d => document.querySelector('iframe[title=\"Brand preview\"]').srcdoc.includes(d)",
            arg=base64.b64encode(settings.media_path(first).read_bytes()).decode())

        t(page, "logo-input").set_input_files(picture(color=(20, 20, 150)))
        t(page, "cleanup-image").wait_for()
        remove(page)
        use(page)
        page.get_by_role("button", name="Save changes").click()
        page.wait_for_function("document.querySelectorAll('.history li').length === 2")
        second = httpx.get(f"{base}/api/brands/{bid}").json()["current"]["logo_uri"]
        assert second != first and opened(settings.media_path(second)).getpixel((3, 3))[3] == 0
        assert settings.media_path(first).is_file()  # older brand versions keep their logo


# 2. Generate: the product photo is cropped and cut out, and the live preview shows it.
def test_product_photo_is_cleaned_and_shown_in_the_live_preview(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture())
        crop(page, 0.02, 0.02, 0.9, 0.9)
        remove(page)
        use(page)
        page.locator("img.thumb").wait_for()
        [photo] = stored(settings, "creatives")
        assert near(opened(photo).size, (352, 176)) and opened(photo).getpixel((3, 3))[3] == 0
        wait_for_preview_of(page, photo)


# 3. Template Builder: a sample is cleaned, and a second one of the same type replaces it in the preview.
def test_builder_sample_is_cleaned_and_a_second_one_replaces_it(live_server, settings):
    base = live_server(good_answer(), removers=[FakeRemover()])
    tid = httpx.post(base + "/api/builder/templates", data={"style": "minimal_product", "prompt": "x"}, timeout=60).json()["template"]["id"]
    with browser_page() as page:
        page.goto(f"{base}/builder#/t/{tid}")
        seen = set()
        for color in (RED, (20, 20, 150)):
            t(page, "sample-image-input").set_input_files(picture(color=color), timeout=20_000)
            t(page, "cleanup-image").wait_for()
            crop(page, 0.02, 0.02, 0.9, 0.9)
            remove(page)
            use(page)
            page.get_by_text("Use the built-in sample").wait_for(state="attached")
            page.wait_for_timeout(300)
            [new] = [p for p in stored(settings, "builder/uploads") if p not in seen]
            seen.add(new)
            assert opened(new).getpixel((3, 3))[3] == 0
            wait_for_preview_of(page, new)


# 4. Reference images: crop only.
def test_references_can_be_cropped_but_not_cut_out(live_server, settings):
    base = live_server(good_answer(), removers=[FakeRemover()])
    with browser_page() as page:
        page.goto(base + "/references")
        t(page, "ref-upload-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        assert t(page, "cleanup-remove").count() == 0 and t(page, "cleanup-method").count() == 0
        crop(page, 0.02, 0.02, 0.52, 0.52)
        use(page)
        t(page, "ref-upload-results").get_by_text("acme.jpg — Added").wait_for()
        [original] = stored(settings, "references", "original*")
        assert near(opened(original).size, (200, 100))

        page.goto(base + "/builder")
        page.get_by_role("button", name="From a reference ad").click()
        t(page, "ref-new-file").set_input_files(picture(color=(20, 20, 150), name="new-ad.jpg"))
        t(page, "cleanup-image").wait_for()
        assert t(page, "cleanup-remove").count() == 0
        crop(page, 0.02, 0.02, 0.52, 0.52)
        use(page)
        expect(t(page, "ref-new-name")).to_have_value("new ad")
        t(page, "ref-new-add").click()
        t(page, "ref-chosen").get_by_text("Using “new ad”").wait_for()
        assert [near(opened(p).size, (200, 100)) for p in stored(settings, "references", "original*")] == [True, True]


# 5. The result is shown over a checkerboard and realistic backgrounds before it is accepted.
def test_result_is_previewed_on_the_right_backgrounds(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    backgrounds = "els => els.map(e => getComputedStyle(e).backgroundColor)"
    with browser_page() as page:
        pick_product(page, base, picture())
        remove(page)
        assert t(page, "cleanup-preview").count() == 3
        text = t(page, "cleanup-dialog").inner_text().lower()
        assert "transparent" in text and "light" in text and "dark" in text
        assert "gradient" in t(page, "cleanup-preview").first.evaluate("e => getComputedStyle(e).backgroundImage")
        assert stored(settings, "creatives") == []  # nothing is used until it is accepted
        t(page, "cleanup-close").click()

        page.goto(base + "/brands#/b/pinespin")
        t(page, "logo-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        remove(page)
        shown = t(page, "cleanup-preview").evaluate_all(backgrounds)
        colors = httpx.get(base + "/api/brands/pinespin").json()["current"]["colors"]
        rgb = lambda h: "rgb({}, {}, {})".format(*bytes.fromhex(h[1:]))  # noqa: E731
        assert rgb(colors["background"]) in shown and rgb(colors["primary"]) in shown


# 6. Each step can be undone in either order; Cancel goes back to the original; closing uploads nothing.
def test_undo_cancel_and_close(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture())
        crop(page, 0.02, 0.02, 0.52, 0.52)
        cropped = size_of(page)
        assert near(cropped, (200, 100))
        remove(page)
        t(page, "cleanup-undo").click()
        expect(t(page, "cleanup-preview")).to_have_count(0)
        assert size_of(page) == cropped
        t(page, "cleanup-undo").click()
        assert size_of(page) == (400, 200) and t(page, "cleanup-undo").is_disabled()

        remove(page)  # the other order: cut out first, then crop
        crop(page, 0.02, 0.02, 0.52, 0.52)
        t(page, "cleanup-undo").click()
        assert size_of(page) == (400, 200) and t(page, "cleanup-preview").count() == 3
        crop(page, 0.02, 0.02, 0.52, 0.52)
        t(page, "cleanup-cancel").click()
        assert size_of(page) == (400, 200) and t(page, "cleanup-preview").count() == 0

        crop(page, 0.02, 0.02, 0.52, 0.52)
        page.keyboard.press("Escape")
        expect(t(page, "cleanup-dialog")).to_have_count(0)
        page.wait_for_timeout(300)
        assert stored(settings, "creatives") == [] and page.locator("img.thumb").count() == 0

        file = picture()  # the same file can be chosen again
        t(page, "product-image-input").set_input_files(file)
        crop(page, 0.02, 0.02, 0.52, 0.52)
        t(page, "cleanup-cancel").click()
        use(page)
        page.locator("img.thumb").wait_for()
        assert [p.read_bytes() for p in stored(settings, "creatives")] == [file["buffer"]]


def test_a_started_crop_can_be_cancelled(live_server):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture())
        assert page.locator("cropper-selection").count() == 0  # no box until Crop is pressed
        start_crop(page)
        t(page, "cleanup-cancel-crop").click()
        assert page.locator("cropper-selection").count() == 0
        assert size_of(page) == (400, 200) and t(page, "cleanup-undo").is_disabled()


# 7. After accepting, only the cleaned image is kept.
def test_the_original_of_a_cleaned_image_is_not_kept(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    file = picture()
    with browser_page() as page:
        pick_product(page, base, file)
        remove(page)
        use(page)
        page.locator("img.thumb").wait_for()
        assert len(stored(settings, "creatives")) == 1
        assert file["buffer"] not in [p.read_bytes() for p in stored(settings, ".")]


# 8. Using an image as it is takes one click and does not change the file.
def test_use_as_is_is_one_click_and_keeps_the_file_byte_for_byte(live_server, settings):
    remover = FakeRemover()
    base = live_server(removers=[remover])
    file = picture((2400, 1200))
    with browser_page() as page:
        pick_product(page, base, file)
        use(page)
        page.locator("img.thumb").wait_for()
        assert [p.read_bytes() for p in stored(settings, "creatives")] == [file["buffer"]] and remover.calls == []


# 9. A failed removal leaves the image as it was, says so, and the owner can carry on.
def test_a_failed_removal_leaves_the_image_and_can_be_followed_by_a_crop(live_server, settings):
    from marketing_automations.cleanup.removers import RemovalFailed

    base = live_server(removers=[FakeRemover(error=RemovalFailed("The background could not be removed."))])
    with browser_page() as page:
        pick_product(page, base, picture())
        t(page, "cleanup-remove").click()
        expect(t(page, "cleanup-message")).to_contain_text("The background could not be removed.")
        assert size_of(page) == (400, 200) and t(page, "cleanup-undo").is_disabled()
        crop(page, 0.02, 0.02, 0.52, 0.52)
        use(page)
        page.locator("img.thumb").wait_for()
        [photo] = stored(settings, "creatives")
        assert near(opened(photo).size, (200, 100))


# 10. The method is the owner's choice: Main by default, a note for the outside service, a visible working state.
def test_method_choice_note_and_working_state(live_server):
    main = FakeRemover()
    other = FakeRemover("secondary", "Secondary (external API)", note="The image is sent to an outside service.")
    base = live_server(removers=[main, other])
    with browser_page() as page:
        pick_product(page, base, picture())
        expect(t(page, "cleanup-method")).to_have_value("main")
        assert t(page, "cleanup-note").count() == 0
        t(page, "cleanup-method").select_option("secondary")
        expect(t(page, "cleanup-note")).to_contain_text("outside service")
        other.hold.clear()
        t(page, "cleanup-remove").click()
        t(page, "cleanup-working").wait_for()
        assert t(page, "cleanup-use").is_disabled()
        other.hold.set()
        expect(t(page, "cleanup-preview")).to_have_count(3)
        assert t(page, "cleanup-working").count() == 0
        assert len(other.calls) == 1 and main.calls == []
        t(page, "cleanup-close").click()
        t(page, "product-image-input").set_input_files(picture())
        expect(t(page, "cleanup-method")).to_have_value("main")  # the choice is not remembered


def test_an_unavailable_method_shows_why_and_cannot_be_run(live_server):
    base = live_server(removers=[FakeRemover(unavailable="Run this once: setup command"), FakeRemover("secondary", "Secondary")])
    with browser_page() as page:
        pick_product(page, base, picture())
        expect(t(page, "cleanup-note")).to_contain_text("setup command")
        assert t(page, "cleanup-remove").is_disabled()
        t(page, "cleanup-method").select_option("secondary")
        assert t(page, "cleanup-remove").is_enabled()


# 11. An SVG logo uploads without the view.
def test_svg_logo_skips_the_view(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#123456"/></svg>'
    with browser_page() as page:
        page.goto(base + "/brands#/b/pinespin")
        t(page, "logo-input").wait_for()
        before = set(stored(settings, "brands/pinespin"))
        with page.expect_response("**/api/brands/pinespin/logo") as response:
            t(page, "logo-input").set_input_files({"name": "logo.svg", "mimeType": "image/svg+xml", "buffer": svg})
        assert response.value.ok and t(page, "cleanup-dialog").count() == 0
        assert [p.suffix for p in stored(settings, "brands/pinespin") if p not in before] == [".svg"]


# 12. Several references: each in turn; Skip all takes the rest as they are; closing leaves one out.
def test_several_references_are_stepped_through(live_server, settings):
    base = live_server(removers=[])
    files = [picture(color=c, name=n) for c, n in ((RED, "a.jpg"), ((20, 150, 20), "b.jpg"), ((20, 20, 150), "c.jpg"), ((90, 90, 20), "d.jpg"))]
    with browser_page() as page:
        page.goto(base + "/references")
        t(page, "ref-upload-input").set_input_files(files)
        expect(t(page, "cleanup-position")).to_have_text("1 of 4")
        t(page, "cleanup-image").wait_for()
        crop(page, 0.02, 0.02, 0.52, 0.52)
        t(page, "cleanup-use").click()
        expect(t(page, "cleanup-position")).to_have_text("2 of 4")
        t(page, "cleanup-close").click()
        expect(t(page, "cleanup-position")).to_have_text("3 of 4")
        t(page, "cleanup-skip-all").click()
        results = t(page, "ref-upload-results")
        for line in ("a.jpg — Added", "b.jpg — Not added", "c.jpg — Added", "d.jpg — Added"):
            results.get_by_text(line).wait_for()
        assert t(page, "cleanup-dialog").count() == 0
        originals = [p.read_bytes() for p in stored(settings, "references", "original*")]
        assert len(originals) == 3 and files[2]["buffer"] in originals and files[3]["buffer"] in originals
        assert sorted(near(opened(p).size, (200, 100)) for p in stored(settings, "references", "original*")) == [False, False, True]


def test_one_reference_has_no_skip_all(live_server):
    base = live_server(removers=[])
    with browser_page() as page:
        page.goto(base + "/references")
        t(page, "ref-upload-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        assert t(page, "cleanup-skip-all").count() == 0 and t(page, "cleanup-position").count() == 0


# 13. An image that is already transparent is reported and left alone.
def test_already_transparent_is_reported_and_left_alone(live_server, settings, product_png):
    remover = FakeRemover()
    base = live_server(removers=[remover])
    with browser_page() as page:
        pick_product(page, base, {"name": "cut.png", "mimeType": "image/png", "buffer": product_png})
        t(page, "cleanup-remove").click()
        expect(t(page, "cleanup-message")).to_contain_text("already has a transparent background")
        assert t(page, "cleanup-undo").is_disabled() and remover.calls == []
        use(page)
        page.locator("img.thumb").wait_for()
        assert [p.read_bytes() for p in stored(settings, "creatives")] == [product_png]


# 14. Size rules: minimum crop, 1600 px, the limit of the upload place, JPEG when opaque and PNG when transparent.
def test_a_tiny_crop_is_refused(live_server):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture())
        start_crop(page)
        draw(page, 0.02, 0.02, 0.05, 0.05)
        t(page, "cleanup-apply-crop").click()
        expect(t(page, "cleanup-message")).to_contain_text("too small")
        t(page, "cleanup-cancel-crop").click()
        assert size_of(page) == (400, 200)


def test_the_crop_box_stays_inside_the_image(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture())
        start_crop(page)
        draw(page, 0.02, 0.02, 1.4, 1.6)
        t(page, "cleanup-apply-crop").click()
        assert near(size_of(page), (392, 196), 4)
        use(page)
        page.locator("img.thumb").wait_for()
        right_edge = opened(stored(settings, "creatives")[0]).convert("RGBA").getpixel((390, 190))
        assert right_edge[3] == 255 and min(right_edge[:3]) > 240  # image, not empty space past the edge


def test_cleaned_images_are_small_enough_and_in_the_right_format(live_server, settings):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        pick_product(page, base, picture((3000, 1500)))
        crop(page, 0.02, 0.02, 0.96, 0.96)
        assert near(size_of(page), (2820, 1410), 20)  # cut at full resolution, reduced only when used
        use(page)
        page.locator("img.thumb").wait_for()
        [photo] = stored(settings, "creatives")
        assert photo.suffix == ".jpg" and max(opened(photo).size) == 1600

        page.goto(base + "/brands#/b/pinespin")
        t(page, "logo-input").wait_for()
        before = set(stored(settings, "brands/pinespin"))
        t(page, "logo-input").set_input_files(picture((1600, 1600), noise=True))
        t(page, "cleanup-image").wait_for()
        remove(page)
        with page.expect_response("**/api/brands/pinespin/logo") as response:
            use(page)
        assert response.value.ok  # the logo limit is 2 MB; this cut-out is larger at full size
        [logo] = [p for p in stored(settings, "brands/pinespin") if p not in before]
        assert logo.suffix == ".png" and logo.stat().st_size <= 2 * 1024 * 1024 and max(opened(logo).size) < 1600


# Choice made with the test plan: a file the browser cannot open skips the view, so the server's error is shown.
def test_an_unreadable_file_shows_the_server_error(live_server):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        open_generate(page, base)
        t(page, "product-image-input").set_input_files({"name": "x.png", "mimeType": "image/png", "buffer": b"not an image"})
        expect(t(page, "error")).to_contain_text("not a readable image")
        assert t(page, "cleanup-dialog").count() == 0


# ADR 0004 #2 still holds on the page behind: its undo shortcut must not fire while the view is open.
def test_the_undo_shortcut_acts_on_the_view_not_on_the_page_behind(live_server):
    base = live_server(removers=[FakeRemover()])
    with browser_page() as page:
        open_generate(page, base)
        for text in ("Cold wallet", "Warm wallet"):  # the second edit is one the page could undo
            t(page, "field-headline").fill(text)
            t(page, "field-headline").blur()
            page.wait_for_timeout(300)
        expect(t(page, "undo-button")).to_be_enabled()
        t(page, "product-image-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        crop(page, 0.02, 0.02, 0.52, 0.52)
        page.keyboard.press("ControlOrMeta+z")
        expect(t(page, "cleanup-undo")).to_be_disabled()
        assert size_of(page) == (400, 200)
        page.keyboard.press("ControlOrMeta+z")
        t(page, "cleanup-close").click()
        page.wait_for_timeout(300)
        assert t(page, "field-headline").input_value() == "Warm wallet"


def test_a_crop_made_while_zoomed_in_takes_exactly_what_is_shown(live_server, settings):
    """The spec asks for an accurate crop on large images: zoom, then crop, and compare the pixels."""
    base = live_server(removers=[])
    big = Image.new("RGB", (2000, 1000), "white")
    ImageDraw.Draw(big).rectangle((1000, 0, 2000, 1000), fill=(0, 0, 200))  # left half white, right half blue
    buf = io.BytesIO()
    big.save(buf, "PNG")
    with browser_page() as page:
        page.goto(base + "/references")
        t(page, "ref-upload-input").set_input_files({"name": "big.png", "mimeType": "image/png", "buffer": buf.getvalue()})
        t(page, "cleanup-image").wait_for()
        start_crop(page)
        b = t(page, "cleanup-stage").bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        for _ in range(8):
            page.mouse.wheel(0, -100)
            page.wait_for_timeout(70)
        draw(page, 0.02, 0.02, 0.98, 0.98)  # the box covers the same share of the screen, but less of the image
        t(page, "cleanup-apply-crop").click()
        expect(t(page, "cleanup-apply-crop")).to_have_count(0)
        width, _ = size_of(page)
        assert 400 < width < 1300
        use(page)
        t(page, "ref-upload-results").get_by_text("Added").wait_for()
        cut = opened(stored(settings, "references", "original*")[0]).convert("RGB")
        edge = next(x for x in range(cut.width) if cut.getpixel((x, 5))[0] < 128)
        assert abs(edge / cut.width - 0.5) < 0.01  # zoomed around the middle, so the colours still meet in the middle


def test_the_crop_box_can_be_moved_and_resized(live_server):
    base = live_server(removers=[])
    box = "e => ({ x: e.x, y: e.y, w: e.width, h: e.height })"
    with browser_page() as page:
        page.goto(base + "/references")
        t(page, "ref-upload-input").set_input_files(picture())
        t(page, "cleanup-image").wait_for()
        start_crop(page)
        stage, selection = t(page, "cleanup-stage").bounding_box(), page.locator("cropper-selection")

        def drag(x, y, dx, dy):
            page.mouse.move(stage["x"] + x, stage["y"] + y)
            page.mouse.down()
            page.mouse.move(stage["x"] + x + dx, stage["y"] + y + dy, steps=5)
            page.mouse.up()

        a = selection.evaluate(box)
        drag(a["x"] + a["w"], a["y"] + a["h"], -100, -60)  # the bottom right corner
        b = selection.evaluate(box)
        assert near((b["x"], b["y"], b["w"], b["h"]), (a["x"], a["y"], a["w"] - 100, a["h"] - 60), 3)
        drag(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, 40, 30)
        c = selection.evaluate(box)
        assert near((c["x"], c["y"], c["w"], c["h"]), (b["x"] + 40, b["y"] + 30, b["w"], b["h"]), 3)
        drag(c["x"] + c["w"] / 2, c["y"] + c["h"] / 2, 2000, 0)  # moving past the edge stops there, same size
        d = selection.evaluate(box)
        assert near((d["x"] + d["w"], d["w"]), (stage["width"], c["w"]), 3)


def test_more_than_the_maximum_says_so(live_server):
    base = live_server(removers=[])
    with browser_page() as page:
        page.goto(base + "/references")
        files = [picture((40, 40), "PNG", (i * 9, 20, 20), f"{i}.png") for i in range(21)]
        t(page, "ref-upload-input").set_input_files(files)
        expect(t(page, "cleanup-position")).to_have_text("1 of 20")
        t(page, "cleanup-skip-all").click()
        t(page, "ref-upload-results").get_by_text("Only the first 20 images were taken.").wait_for()
