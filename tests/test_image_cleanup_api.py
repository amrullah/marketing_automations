"""Acceptance tests (HTTP): background removal and upload rules of image cleanup (spec image-cleanup, ADR 0010)."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, FakeRemover, good_answer

URL = "/api/images/remove-background"


def photo(fmt="JPEG", size=(400, 200), color=(150, 20, 20)) -> bytes:
    """A dark rectangle on a white box, like a logo sent without transparency."""
    img = Image.new("RGB", size, "white")
    w, h = size
    ImageDraw.Draw(img).rectangle((w // 4, h // 4, w * 3 // 4, h * 3 // 4), fill=color)
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def make(settings, *removers, answers=()):
    return TestClient(create_app(settings, backend=FakeBackend(*answers), removers=list(removers)))


def remove(client, data, method="main"):
    return client.post(URL, files={"image": ("acme logo.jpg", data, "image/jpeg")}, data={"method": method})


def files_under(settings):
    return {p for p in settings.media_root.rglob("*") if p.is_file() and p.suffix in {".png", ".jpg", ".webp"}}


# Criterion: a logo or photo on a plain background comes out transparent; nothing is stored on the way.
def test_removal_returns_a_transparent_png_and_stores_nothing(settings):
    client = make(settings, FakeRemover())
    before = files_under(settings)
    r = remove(client, photo())
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    out = Image.open(io.BytesIO(r.content))
    assert out.format == "PNG" and out.size == (400, 200)
    assert out.getpixel((2, 2))[3] == 0 and out.getpixel((200, 100))[3] == 255
    assert files_under(settings) == before


# Criterion: an image that is already transparent is reported as such and left alone.
def test_an_already_transparent_image_is_reported_and_no_method_runs(settings, product_png):
    remover = FakeRemover()
    r = remove(make(settings, remover), product_png)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "already_transparent"
    assert "already has a transparent background" in r.json()["detail"]["message"]
    assert remover.calls == []


# Criterion: an error in background removal shows a clear message.
def test_a_failure_is_a_plain_message(settings):
    from marketing_automations.cleanup.removers import RemovalFailed

    client = make(settings, FakeRemover(error=RemovalFailed("The background could not be removed.")))
    r = remove(client, photo())
    assert r.status_code == 502 and r.json()["detail"] == "The background could not be removed."


def test_an_unexpected_crash_is_a_plain_message_without_internals(settings):
    r = remove(make(settings, FakeRemover(error=RuntimeError("onnx: bad node 0x7f"))), photo())
    assert r.status_code == 502
    assert "background" in r.json()["detail"].lower() and "onnx" not in r.json()["detail"]


@pytest.mark.parametrize("data, text", [(b"not an image", "not a readable image"), (b"x" * (5 * 1024 * 1024 + 1), "larger than 5 MB")])
def test_the_existing_upload_rules_apply(settings, data, text):
    remover = FakeRemover()
    r = remove(make(settings, remover), data)
    assert r.status_code == 422 and text in r.json()["detail"] and remover.calls == []


# Criterion: the owner can choose the method, and is told when one sends the image to an outside service.
def test_the_default_methods_are_main_first_then_the_outside_service(settings):
    client = TestClient(create_app(settings, use_default_backend=False))
    main, secondary = client.get("/api/images/removers").json()
    assert (main["key"], main["label"], main["note"]) == ("main", "Main (backend)", None)
    assert (secondary["key"], secondary["label"]) == ("secondary", "Secondary (external API)")
    assert "outside service" in secondary["note"] and secondary["available"] is True


def test_only_the_chosen_method_runs_and_a_failure_never_switches(settings):
    from marketing_automations.cleanup.removers import RemovalFailed

    main, other = FakeRemover(error=RemovalFailed("No.")), FakeRemover("secondary", "Secondary (external API)")
    client = make(settings, main, other)
    assert remove(client, photo()).status_code == 502
    assert len(main.calls) == 1 and other.calls == []
    assert remove(client, photo(), "secondary").status_code == 200
    assert len(main.calls) == 1 and len(other.calls) == 1
    assert remove(client, photo(), "nope").status_code == 422


def test_an_unavailable_method_is_listed_with_the_reason_and_refused(settings):
    remover = FakeRemover(unavailable="Run: setup command")
    client = make(settings, remover)
    listed = client.get("/api/images/removers").json()[0]
    assert listed["available"] is False and listed["reason"] == "Run: setup command"
    r = remove(client, photo())
    assert r.status_code == 503 and "Run: setup command" in r.json()["detail"] and remover.calls == []


# Criterion (Template Builder): a second sample of the same type is a new address, so the preview reloads.
def test_a_second_sample_image_gets_a_new_address(settings):
    client = make(settings, answers=[good_answer()])
    tid = client.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "x"}).json()["template"]["id"]

    def upload(color):
        r = client.post(f"/api/builder/templates/{tid}/sample-image", files={"file": ("s.png", photo("PNG", color=color), "image/png")})
        assert r.status_code == 200
        return r.json()

    first, second = upload((150, 20, 20)), upload((20, 20, 150))
    assert first["uri"] != second["uri"]
    assert client.get(second["url"]).content == photo("PNG", color=(20, 20, 150))
