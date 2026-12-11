"""Colour extraction (ADR 0003 #3): deterministic, Pillow only, with role heuristics and their markers."""

import io
import random

import pytest
from PIL import Image, ImageDraw

from marketing_automations.brand.extract import (
    ExtractionError, Tuning, delta_e76, extract, hue_gap, parse_crop, rgb_to_lab, suggest_roles,
)


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def screenshot() -> bytes:
    """White page, navy header, orange button, dark text lines."""
    im = Image.new("RGB", (1200, 800), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1200, 120), fill="#1F3A5F")
    d.rectangle((100, 500, 400, 580), fill="#E4572E")
    for y in range(200, 450, 30):
        d.rectangle((100, y, 900, y + 12), fill="#222222")
    return png(im)


def ad_with_product_photo() -> bytes:
    """Cream background, a big noisy brown 'product photo' on the right, a small teal brand block on the left."""
    rnd = random.Random(7)
    im = Image.new("RGB", (1000, 1000), "#F4EBDD")
    d = ImageDraw.Draw(im)
    for y in range(150, 900, 6):
        for x in range(450, 950, 6):
            v = rnd.randint(-25, 25)
            d.rectangle((x, y, x + 5, y + 5), fill=(120 + v, 72 + v, 40 + v))
    d.rectangle((60, 150, 380, 260), fill="#0F7C80")
    d.rectangle((60, 700, 300, 760), fill="#F2C14E")
    d.rectangle((60, 320, 380, 340), fill="#2B1B12")
    return png(im)


def roles(result: dict) -> dict:
    return {k: (v["hex"], v["source"]) for k, v in result["roles"].items()}


# ---------------------------------------------------------------- determinism

def test_same_image_and_crop_give_exactly_the_same_result():
    data = screenshot()
    first = extract(data)
    assert first == extract(data)
    assert extract(data, [0, 0, 1, 0.5]) == extract(data, [0, 0, 1, 0.5])


def test_fixture_swatches_and_roles_are_exact():
    r = extract(screenshot())
    assert r["extractor_version"] == 1 and r["crop"] is None
    assert [(s["hex"], s["area"], s["neutral"]) for s in r["swatches"]] == [
        ("#FFFFFF", 0.7251, True), ("#1F3A5F", 0.152, False), ("#222222", 0.0977, True), ("#E4572E", 0.0252, False),
    ]  # areas match the drawing: header 15 %, nine text lines ~9.75 %, button 2.5 %
    assert roles(r) == {
        "primary": ("#1F3A5F", "image"), "secondary": ("#D2D8DF", "derived"), "accent": ("#E4572E", "image"),
        "background": ("#FFFFFF", "image"), "text": ("#222222", "image"),
    }


def test_crop_extracts_from_that_region_only():
    r = extract(screenshot(), [0, 0, 1, 0.15])  # just the header
    assert r["crop"] == [0, 0, 1, 0.15]
    assert r["swatches"][0]["hex"] == "#1F3A5F"
    assert "#E4572E" not in [s["hex"] for s in r["swatches"]]


# ---------------------------------------------------------------- role heuristics

def test_product_photo_dominates_until_cropped_out():
    data = ad_with_product_photo()
    whole = extract(data)
    assert whole["roles"]["background"]["hex"] == "#F4EBDD"
    # The brown photo is the biggest coloured area, so it wins primary: the reason crop exists.
    assert whole["roles"]["primary"]["hex"] != "#0F7C80"
    left = extract(data, [0, 0, 0.42, 1])
    assert roles(left)["primary"] == ("#0F7C80", "image")
    assert roles(left)["accent"] == ("#F2C14E", "image")
    assert roles(left)["text"] == ("#2B1B12", "image")


def test_monochrome_brand_marks_guesses():
    im = Image.new("RGB", (600, 600), "#F7F7F7")
    d = ImageDraw.Draw(im)
    d.rectangle((100, 100, 500, 200), fill="#111111")
    d.rectangle((100, 300, 500, 350), fill="#666666")
    r = roles(extract(png(im)))
    assert r["background"] == ("#F7F7F7", "image") and r["text"] == ("#111111", "image")
    assert r["primary"] == ("#666666", "fallback") and r["accent"] == ("#666666", "fallback")
    assert r["secondary"][1] == "derived"


def test_single_colour_image_falls_back_for_text():
    r = roles(extract(png(Image.new("RGB", (300, 300), "#D7263D"))))
    assert r["background"] == ("#D7263D", "image")
    assert r["text"] == ("#000000", "fallback") or r["text"] == ("#FFFFFF", "fallback")
    assert r["primary"][1] == "fallback" and r["accent"][1] == "fallback" and r["secondary"][1] == "derived"


def test_transparent_pixels_are_ignored_and_cutout_logo_gets_white_background():
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((50, 50, 350, 350), fill=(200, 30, 60, 255))
    r = extract(png(im))
    assert [s["hex"] for s in r["swatches"]] == ["#C81E3C"]
    assert roles(r)["background"] == ("#FFFFFF", "fallback")
    assert roles(r)["primary"] == ("#C81E3C", "image")


def test_fully_transparent_image_is_rejected():
    with pytest.raises(ExtractionError, match="transparent"):
        extract(png(Image.new("RGBA", (50, 50), (0, 0, 0, 0))))


def test_accent_needs_a_different_hue():
    # Two blues and an orange: the second blue is not an accent even though it is vivid.
    sw = [
        {"hex": "#FFFFFF", "area": 0.6, "lightness": 100, "chroma": 0, "hue": 0, "neutral": True, "border": 100},
        {"hex": "#1F3A8F", "area": 0.2, "lightness": 27, "chroma": 50, "hue": 290, "neutral": False, "border": 0},
        {"hex": "#3060FF", "area": 0.1, "lightness": 47, "chroma": 80, "hue": 295, "neutral": False, "border": 0},
        {"hex": "#FF7A00", "area": 0.05, "lightness": 67, "chroma": 75, "hue": 60, "neutral": False, "border": 0},
        {"hex": "#111111", "area": 0.05, "lightness": 5, "chroma": 0, "hue": 0, "neutral": True, "border": 0},
    ]
    r = suggest_roles(sw)
    assert r["primary"]["hex"] == "#1F3A8F" and r["accent"]["hex"] == "#FF7A00"
    assert r["secondary"]["hex"] == "#3060FF" and r["text"]["hex"] == "#111111"


# ---------------------------------------------------------------- colour maths and inputs

def test_lab_conversion_and_delta_e():
    assert rgb_to_lab((255, 255, 255)) == pytest.approx((100, 0, 0), abs=0.05)
    assert rgb_to_lab((0, 0, 0)) == pytest.approx((0, 0, 0), abs=0.05)
    red = rgb_to_lab((255, 0, 0))
    assert red == pytest.approx((53.24, 80.09, 67.20), abs=0.05)
    assert delta_e76(red, red) == 0
    assert hue_gap(350, 10) == 20 and hue_gap(10, 200) == 170


def test_near_identical_colours_are_merged():
    im = Image.new("RGB", (200, 100), "#E4572E")
    ImageDraw.Draw(im).rectangle((100, 0, 200, 100), fill="#E65930")  # ΔE ~1
    r = extract(png(im))
    assert len(r["swatches"]) == 1 and r["swatches"][0]["area"] == 1.0
    split = extract(png(im), t=Tuning(merge_delta_e=0.5))
    assert len(split["swatches"]) == 2


@pytest.mark.parametrize("crop", [[0, 0, 2, 1], [0.5, 0.5, 0.5, 0.6], ["a", 0, 1, 1], [0, 0, 1]])
def test_bad_crops_are_rejected(crop):
    with pytest.raises(ExtractionError):
        parse_crop(crop)


def test_whole_image_crop_is_no_crop():
    assert parse_crop([0, 0, 1, 1]) is None and parse_crop(None) is None


def test_exif_orientation_is_applied():
    im = Image.new("RGB", (200, 100), "#FFFFFF")
    ImageDraw.Draw(im).rectangle((0, 0, 100, 100), fill="#1F3A5F")  # navy on the LEFT half as stored
    exif = Image.Exif()
    exif[0x0112] = 6  # "rotate 90° clockwise to display"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif, quality=95)
    top = extract(buf.getvalue(), [0, 0, 1, 0.5])  # displayed upright, the navy half is at the top
    assert top["swatches"][0]["hex"].startswith("#1")
