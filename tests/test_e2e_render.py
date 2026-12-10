"""Real Chromium renders. These prove the pipeline works end to end."""

from PIL import Image

from marketing_automations.brand.loader import load_brand
from marketing_automations.builder.compiler import CompileInput, compile_document
from marketing_automations.builder.models import CANVAS_SIZE, TemplateSettings
from marketing_automations.builder.seed import load_seed_parts
from marketing_automations.engine.renderer import Renderer
from marketing_automations.engine.validation import validate_render


def test_api_generates_validated_variations(client, settings, product_png):
    variations = [
        {"headline": "Style That Speaks", "offer": "Starting at ₹899", "cta": "Shop Now"},
        # Long text exercises shrink-to-fit.
        {
            "headline": "The thoughtfully crafted leather wallet he will actually carry every day",
            "offer": "Premium full-grain leather · Code WELCOME10 for 10% off",
            "cta": "Shop the range",
        },
    ]
    import json

    resp = client.post(
        "/api/runs",
        data={"brand": "wineskin", "template_id": "minimal_product", "variations": json.dumps(variations)},
        files={"product_image": ("wallet.png", product_png, "image/png")},
    )
    assert resp.status_code == 201, resp.text
    run = resp.json()
    assert run["status"] == "passed", run
    assert run["template_id"] == "minimal_product" and run["revision_id"]
    assert len(run["variations"]) == 2

    for v in run["variations"]:
        assert v["issues"] == []
        img_resp = client.get(v["image_url"])
        assert img_resp.status_code == 200
        out = settings.runs_dir / run["id"] / f"variation_{v['index']}.png"
        with Image.open(out) as img:
            assert img.size == (1080, 1350)

    # History is persisted and retrievable.
    assert client.get(f"/api/runs/{run['id']}").json()["id"] == run["id"]
    assert run["id"] in [r["id"] for r in client.get("/api/runs").json()]


def test_overflowing_text_is_caught_by_validation(settings, product_png, tmp_path):
    product = tmp_path / "product.png"
    product.write_bytes(product_png)
    brand = load_brand("wineskin", settings.clients_dir)
    seed = load_seed_parts()
    html = compile_document(CompileInput(
        html=seed["html"], css=seed["css"], settings=TemplateSettings.model_validate(seed["settings"]),
        values={"headline": "absurdly long headline " * 30, "offer": "ok", "cta": "Shop Now"},
        colors=brand.color_set(), product_image=product, logo=brand.logo_path, brand_fonts=brand.fonts,
    ))
    html_path, png_path = tmp_path / "v.html", tmp_path / "v.png"
    html_path.write_text(html, encoding="utf-8")

    with Renderer() as renderer:
        report = renderer.render(html_path, png_path, CANVAS_SIZE)

    issues = validate_render(report, png_path, CANVAS_SIZE)
    assert any("headline" in i and "does not fit" in i for i in issues)
