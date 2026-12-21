"""The real background removal model (ADR 0010 #10). Free, but needs the model file and 5-10 GB of memory.

Excluded by default. Run:  uv run pytest -m local_model
"""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from marketing_automations.cleanup.local import LocalRemover
from marketing_automations.cleanup.service import remove_background
from marketing_automations.design.fonts import FONTS_DIR

pytestmark = pytest.mark.local_model


def cut(img) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    out = Image.open(io.BytesIO(remove_background(buf.getvalue(), LocalRemover())))
    assert out.format == "PNG" and out.size == img.size
    return out


def test_a_logo_on_a_white_box_gets_a_clean_transparent_background():
    img = Image.new("RGB", (1000, 500), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((80, 130, 320, 370), fill="#1F3A5F")
    font = next(FONTS_DIR.glob("montserrat-700.*"))
    d.text((370, 180), "ACME", fill="#1F3A5F", font=ImageFont.truetype(str(font), 150))
    out = cut(img)
    alpha = out.getchannel("A")
    assert max(alpha.getpixel(p) for p in ((5, 5), (994, 5), (5, 494), (994, 494), (345, 250))) < 10
    assert alpha.getpixel((200, 250)) > 245
    # On the logo's own dark colour no light box or halo may be left: hardly any pixel is much lighter.
    on = Image.new("RGBA", out.size, "#1F3A5F")
    on.alpha_composite(out)
    assert sum(on.convert("L").histogram()[130:]) / (1000 * 500) < 0.01


def test_a_product_on_a_plain_background_is_kept_whole():
    img = Image.new("RGB", (900, 700), "#F2F2F0")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((150, 150, 750, 560), radius=50, fill="#784828")
    d.rounded_rectangle((185, 185, 715, 525), radius=35, outline="#DCB478", width=6)
    alpha = cut(img).getchannel("A")
    assert alpha.getpixel((20, 20)) < 10
    inside = alpha.crop((180, 180, 720, 530))
    assert sum(inside.histogram()[230:]) / (540 * 350) > 0.99  # no holes
