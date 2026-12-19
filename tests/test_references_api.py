"""Reference library acceptance tests (spec reference-library, ADR 0007), through the HTTP API with the fake AI."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from marketing_automations.api.app import create_app
from tests.fakes import FakeBackend, good_answer


def png(color="#0F7C80", size=(1200, 900)) -> bytes:
    im = Image.new("RGB", size, color)
    ImageDraw.Draw(im).rectangle((100, 100, 500, 300), fill="#F2C14E")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def gif() -> bytes:
    buf = io.BytesIO()
    Image.new("P", (20, 20)).save(buf, "GIF")
    return buf.getvalue()


def make_client(settings, *answers):
    backend = FakeBackend(*answers)
    return TestClient(create_app(settings, backend=backend)), backend


def upload(c, data=None, filename="Summer_sale-ad.png", ctype="image/png", **form):
    return c.post("/api/references", files={"file": (filename, data if data is not None else png(), ctype)}, data=form)


def create_from(c, reference_id, **data):
    return c.post("/api/builder/templates", data={"style": "minimal_product", "reference_id": reference_id, **data})


def made_from(c, rid):
    return c.get(f"/api/references/{rid}").json()["templates"]


def test_references_page_is_served_and_in_every_nav(settings):
    c = TestClient(create_app(settings))
    for path in ["/", "/builder", "/brands", "/references"]:
        page = c.get(path).text
        assert 'href="/references"' in page and page.count('class="active"') == 1
    assert 'class="active">References' in c.get("/references").text


def test_several_images_upload_separately_and_a_bad_one_does_not_stop_the_rest(settings):
    c, _ = make_client(settings)
    results = [
        upload(c, png("#111111"), "a.png"),
        upload(c, b"x" * (5 * 1024 * 1024 + 1), "big.png"),
        upload(c, gif(), "anim.gif", "image/gif"),
        upload(c, b"not an image at all", "broken.png"),
        upload(c, png("#222222"), "b.png"),
    ]
    assert [r.status_code for r in results] == [201, 413, 415, 422, 201]
    assert all("detail" in r.json() for r in results[1:4])
    listed = c.get("/api/references").json()
    assert sorted(r["name"] for r in listed) == ["a", "b"]


def test_default_name_comes_from_the_file_name_and_can_be_given(settings):
    c, _ = make_client(settings)
    assert upload(c, png("#333333"), "Summer_sale-ad.png").json()["name"] == "Summer sale ad"
    assert upload(c, png("#444444"), "x.png", name="Tech ad").json()["name"] == "Tech ad"


def test_details_are_optional_and_editable_but_the_name_is_required(settings):
    c, _ = make_client(settings)
    rid = upload(c).json()["id"]
    ok = c.patch(f"/api/references/{rid}", json={"name": "Tech ad", "source_url": "https://pinterest.com/pin/1",
                                                   "note": "nice hook", "tags": ["SaaS", " lifestyle "]})
    assert ok.status_code == 200, ok.text
    detail = c.get(f"/api/references/{rid}").json()
    assert detail["name"] == "Tech ad" and detail["note"] == "nice hook"
    assert detail["source_url"] == "https://pinterest.com/pin/1" and detail["tags"] == ["lifestyle", "saas"]
    assert c.patch(f"/api/references/{rid}", json={"name": "  "}).status_code == 422
    assert c.patch(f"/api/references/{rid}", json={"source_url": "javascript:alert(1)"}).status_code == 422
    assert c.patch(f"/api/references/{rid}", json={"source_url": None, "note": None, "tags": []}).status_code == 200


def test_tags_are_suggested_normalised_and_filter_the_list(settings):
    c, _ = make_client(settings)
    a = upload(c, png("#555555"), "a.png").json()["id"]
    b = upload(c, png("#666666"), "b.png").json()["id"]
    c.patch(f"/api/references/{a}", json={"tags": ["SaaS", "tech"]})
    c.patch(f"/api/references/{b}", json={"tags": [" saas ", "furniture"]})
    tags = c.get("/api/references/tags").json()
    assert {t["text"]: t["count"] for t in tags} == {"saas": 2, "tech": 1, "furniture": 1}
    assert tags[0]["text"] == "saas"  # most used first
    assert {r["id"] for r in c.get("/api/references", params={"tag": "saas"}).json()} == {a, b}
    assert [r["id"] for r in c.get("/api/references", params={"tag": "tech"}).json()] == [a]
    assert c.get("/api/references", params={"tag": "nope"}).json() == []


def test_the_same_image_twice_reuses_the_existing_reference(settings):
    c, _ = make_client(settings)
    first = upload(c, png("#777777"), "one.png")
    again = upload(c, png("#777777"), "other-name.png")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["existing"] is True and again.json()["id"] == first.json()["id"]
    assert len(c.get("/api/references").json()) == 1


def test_uploaded_files_are_served_from_media(settings):
    c, _ = make_client(settings)
    ref = upload(c).json()
    assert ref["thumb_url"].startswith("/media/references/")
    thumb = c.get(ref["thumb_url"])
    assert thumb.status_code == 200 and max(Image.open(io.BytesIO(thumb.content)).size) <= 320
    assert c.get(ref["image_url"]).status_code == 200


def test_picking_a_saved_reference_starts_a_template_with_its_shrunk_image(settings):
    c, backend = make_client(settings, good_answer())
    rid = upload(c).json()["id"]
    out = create_from(c, rid, prompt="")
    assert out.status_code == 201, out.text
    assert "image" in json.dumps(backend.requests[0].messages)
    state = c.get(f"/api/builder/templates/{out.json()['template']['id']}").json()
    assert state["reference_url"]
    assert c.get(state["reference_url"]).status_code == 200


def test_uploading_in_the_builder_adds_the_image_to_the_library_first(settings):
    c, _ = make_client(settings, good_answer())
    rid = upload(c, name="Fresh find").json()["id"]
    assert create_from(c, rid).status_code == 201
    assert [r["name"] for r in c.get("/api/references").json()] == ["Fresh find"]


def test_create_no_longer_takes_a_reference_file(settings):
    c, backend = make_client(settings, good_answer())
    r = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "wallet ad"},
               files={"reference": ("r.png", png(), "image/png")})
    assert r.status_code == 201 and "image" not in json.dumps(backend.requests[0].messages)


def test_unknown_reference_id_is_not_found(settings):
    c, _ = make_client(settings)
    assert create_from(c, "nope").status_code == 404
    assert c.get("/api/references/nope").status_code == 404


def test_retired_reference_leaves_the_picker_but_stays_on_the_page_and_can_be_restored(settings):
    c, _ = make_client(settings, good_answer())
    rid = upload(c).json()["id"]
    assert c.post(f"/api/references/{rid}/retire").status_code == 200
    assert c.get("/api/references").json() == []
    shown = c.get("/api/references", params={"include_retired": "true"}).json()
    assert [(r["id"], r["status"]) for r in shown] == [(rid, "retired")]
    assert create_from(c, rid).status_code == 409
    again = upload(c)  # same bytes: the existing, retired reference comes back
    assert again.status_code == 200 and again.json()["status"] == "retired"
    assert c.post(f"/api/references/{rid}/restore").status_code == 200
    assert [r["id"] for r in c.get("/api/references").json()] == [rid]
    assert create_from(c, rid).status_code == 201


def test_one_reference_starts_several_templates_and_the_detail_lists_them(settings):
    c, _ = make_client(settings, good_answer(), good_answer(), good_answer())
    rid = upload(c).json()["id"]
    t1 = create_from(c, rid).json()["template"]["id"]
    t2 = create_from(c, rid).json()["template"]["id"]
    t3 = create_from(c, rid).json()["template"]["id"]
    assert made_from(c, rid) == [] and c.get("/api/references").json()[0]["template_count"] == 0  # drafts not listed
    c.post(f"/api/builder/templates/{t1}/save", json={"name": "First"})
    c.post(f"/api/builder/templates/{t2}/save", json={"name": "Second"})
    listed = made_from(c, rid)
    assert [t["id"] for t in listed] == [t2, t1] and {t["name"] for t in listed} == {"First", "Second"}
    assert c.get("/api/references").json()[0]["template_count"] == 2
    assert t3 not in {t["id"] for t in listed}


def test_retiring_a_reference_or_a_template_keeps_the_link_and_the_template(settings):
    c, _ = make_client(settings, good_answer())
    rid = upload(c).json()["id"]
    tid = create_from(c, rid).json()["template"]["id"]
    c.post(f"/api/builder/templates/{tid}/save", json={"name": "Keeper"})
    before = c.get(f"/api/builder/templates/{tid}").json()["template"]
    c.post(f"/api/references/{rid}/retire")
    after = c.get(f"/api/builder/templates/{tid}").json()["template"]
    assert before["name"] == after["name"] and before["status"] == after["status"]
    assert [t["id"] for t in made_from(c, rid)] == [tid]
    c.post(f"/api/builder/templates/{tid}/retire")
    listed = made_from(c, rid)
    assert [t["id"] for t in listed] == [tid] and listed[0]["status"] == "retired"


def test_a_duplicate_inherits_the_reference(settings):
    c, backend = make_client(settings, good_answer())
    rid = upload(c).json()["id"]
    tid = create_from(c, rid).json()["template"]["id"]
    c.post(f"/api/builder/templates/{tid}/save", json={"name": "Original"})
    dup = c.post("/api/builder/templates", data={"from_template_id": tid, "name": "Copy"})
    assert dup.status_code == 201 and len(backend.requests) == 1
    c.post(f"/api/builder/templates/{dup.json()['template']['id']}/save", json={"name": "Copy"})
    assert {t["name"] for t in made_from(c, rid)} == {"Original", "Copy"}


def test_templates_without_a_reference_work_as_before(settings):
    c, backend = make_client(settings, good_answer())
    out = c.post("/api/builder/templates", data={"style": "minimal_product", "prompt": "wallet ad"})
    assert out.status_code == 201
    state = c.get(f"/api/builder/templates/{out.json()['template']['id']}").json()
    assert state["reference_url"] is None and c.get("/api/references").json() == []
