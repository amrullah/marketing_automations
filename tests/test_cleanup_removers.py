"""Unit tests: background removal behind its protocol (ADR 0010 #3-#6). No model and no network."""

import io
import json
import threading
import time

import httpx
import pytest
from PIL import Image, ImageDraw

from marketing_automations.cleanup import local
from marketing_automations.cleanup.local import MODEL, LocalRemover
from marketing_automations.cleanup.nobg import NobgRemover
from marketing_automations.cleanup.removers import AlreadyTransparent, RemovalFailed, RemoverUnavailable
from marketing_automations.cleanup.service import has_transparent_background, remove_background
from tests.fakes import FakeRemover


def png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def cutout(size=(100, 100), box=(20, 20, 80, 80)):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle(box, fill=(150, 20, 20, 255))
    return img


# --- transparency check ---

def test_only_a_really_transparent_background_counts():
    assert has_transparent_background(cutout())
    assert not has_transparent_background(Image.new("RGB", (100, 100), "white"))
    assert not has_transparent_background(Image.new("RGBA", (100, 100), (255, 255, 255, 255)))
    stray = Image.new("RGBA", (100, 100), (255, 255, 255, 255))
    stray.putpixel((0, 0), (0, 0, 0, 0))
    assert not has_transparent_background(stray)  # one stray pixel is not a cut-out


def test_palette_transparency_counts():
    img = Image.new("P", (10, 10), 0)
    img.putpalette([255, 255, 255, 0, 0, 0])
    img.putpixel((5, 5), 1)
    buf = io.BytesIO()
    img.save(buf, "PNG", transparency=0)
    with pytest.raises(AlreadyTransparent):
        remove_background(buf.getvalue(), FakeRemover())


def test_a_partly_transparent_image_is_put_on_white_before_a_method_sees_it():
    """The hidden colour of transparent pixels must not reach the model as a black patch."""
    seen = []

    class Spy(FakeRemover):
        def remove(self, image):
            seen.append(image.copy())
            return super().remove(image)

    img = Image.new("RGBA", (100, 100), (150, 20, 20, 255))
    img.paste((0, 0, 0, 0), (0, 0, 10, 10))
    remove_background(png(img), Spy())
    assert seen[0].mode == "RGB" and seen[0].getpixel((2, 2)) == (255, 255, 255)


def test_exif_rotation_is_applied():
    img = Image.new("RGB", (60, 30), (150, 20, 20))
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    out = Image.open(io.BytesIO(remove_background(buf.getvalue(), FakeRemover())))
    assert out.size == (30, 60)


# --- the local model ---

@pytest.fixture
def fake_rembg(monkeypatch, tmp_path):
    """Stand-ins for the two rembg calls; `log` records what the remover did, in order."""
    log = []
    monkeypatch.setattr(local, "model_file", lambda: tmp_path / "model.onnx")
    (tmp_path / "model.onnx").write_bytes(b"x")

    class Session:
        def __del__(self):
            log.append("released")

    def new_session(name, sess_opts):
        log.append(("load", name, sess_opts.enable_cpu_mem_arena))
        return Session()

    def run(image, session):
        log.append("run")
        return image.convert("RGBA")

    monkeypatch.setattr(local, "_new_session", new_session)
    monkeypatch.setattr(local, "_run", run)
    return log


def test_the_model_is_always_named_and_never_the_rembg_default(fake_rembg):
    """rembg's own default is RMBG-2.0, which is not licensed for commercial use (ADR 0010 #6)."""
    LocalRemover().remove(Image.new("RGB", (10, 10)))
    assert MODEL == "birefnet-general-lite"
    assert fake_rembg == [("load", MODEL, False), "run", "released"]  # arena off, released after use


def test_the_session_really_used_is_birefnet_lite(monkeypatch):
    import rembg

    names = []
    monkeypatch.setattr(rembg, "new_session", lambda name, sess_opts: names.append(name))
    local._new_session(MODEL, sess_opts=None)
    assert names == ["birefnet-general-lite"]


def test_the_model_is_released_after_a_failure(fake_rembg, monkeypatch):
    def broken(image, session):
        raise MemoryError

    monkeypatch.setattr(local, "_run", broken)
    with pytest.raises(MemoryError):
        LocalRemover().remove(Image.new("RGB", (10, 10)))
    import gc
    gc.collect()
    assert fake_rembg[-1] == "released"


def test_one_removal_at_a_time(fake_rembg, monkeypatch):
    running, most = [], []

    def slow(image, session):
        running.append(1)
        most.append(len(running))
        time.sleep(0.05)
        running.pop()
        return image

    monkeypatch.setattr(local, "_run", slow)
    remover = LocalRemover()
    threads = [threading.Thread(target=remover.remove, args=(Image.new("RGB", (10, 10)),)) for _ in range(3)]
    [th.start() for th in threads]
    [th.join() for th in threads]
    assert most == [1, 1, 1]


def test_a_missing_model_is_unavailable_and_never_downloaded(monkeypatch):
    monkeypatch.setattr(local, "model_file", lambda: None)
    monkeypatch.setattr(local, "_new_session", lambda *a, **k: pytest.fail("a removal must not load or download"))
    remover = LocalRemover()
    assert "uv run python scripts/fetch_cleanup_model.py" in remover.unavailable_reason()
    with pytest.raises(RemoverUnavailable):
        remove_background(png(Image.new("RGB", (10, 10))), remover)
    with pytest.raises(RemoverUnavailable):
        remover.remove(Image.new("RGB", (10, 10)))


def test_model_file_finds_an_installed_model(monkeypatch, tmp_path):
    for name in ("U2NET_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("REMBG_HOME", str(tmp_path / "rembg"))
    assert local.model_file() is None
    path = tmp_path / "rembg" / "models" / MODEL / f"{MODEL}.onnx"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    assert local.model_file() == path


# --- nobg ---

def nobg(handler):
    return NobgRemover(transport=httpx.MockTransport(handler))


def limit(code):
    return lambda request: httpx.Response(429, headers={"Retry-After": "30"}, json={"error": {
        "code": code, "message": "x", "requestId": "00000000-0000-0000-0000-000000000000"}})


def test_nobg_sends_only_the_image_with_a_generic_name_and_the_format():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, content=png(cutout()), headers={"Content-Type": "image/png"})

    out = nobg(handler).remove(Image.new("RGB", (100, 100), "white"))
    assert out.size == (100, 100) and out.getpixel((0, 0))[3] == 0
    [request] = requests
    assert str(request.url) == "https://api.nobg.akshit.io/api/v1/remove-background" and request.method == "POST"
    body = request.content
    assert body.count(b"Content-Disposition") == 2
    assert b'name="image"; filename="image.png"' in body and b'name="format"' in body


@pytest.mark.parametrize("code, words", [
    ("rate_limited", "Wait a minute"), ("daily_limit_reached", "daily limit is used up"),
    ("monthly_limit_reached", "monthly limit"),
])
def test_each_nobg_limit_has_its_own_message_and_is_not_retried(code, words):
    calls = []

    def handler(request):
        calls.append(1)
        return limit(code)(request)

    with pytest.raises(RemovalFailed, match=words) as error:
        nobg(handler).remove(Image.new("RGB", (10, 10)))
    assert "Main" in str(error.value) and calls == [1]


def refused(request):
    raise httpx.ConnectError("refused", request=request)


def slow(request):
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize("handler", [
    refused, slow,
    lambda r: httpx.Response(502, json={"error": {"code": "processing_failed", "message": "secret detail"}}),
    lambda r: httpx.Response(503, text="<html>down</html>"),
    lambda r: httpx.Response(429, text="<html>blocked</html>"),
    lambda r: httpx.Response(500, json=["odd"]),
    lambda r: httpx.Response(500, json={"error": "odd"}),
    lambda r: httpx.Response(200, text="<html>hello</html>"),
    lambda r: httpx.Response(302, headers={"Location": "https://elsewhere.example/"}),
])
def test_any_other_nobg_problem_is_a_plain_message(handler):
    with pytest.raises(RemovalFailed) as error:
        nobg(handler).remove(Image.new("RGB", (10, 10)))
    assert "Main" in str(error.value) and "secret" not in str(error.value) and "html" not in str(error.value)


def test_nobg_rejecting_the_image_says_so():
    handler = lambda r: httpx.Response(415, content=json.dumps({"error": {"code": "unsupported_format"}}))  # noqa: E731
    with pytest.raises(RemovalFailed, match="could not read this image"):
        nobg(handler).remove(Image.new("RGB", (10, 10)))
