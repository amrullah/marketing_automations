"""Acceptance tests (API): the global instant-check limits."""

DEFAULTS = {"hook_max_words": 7, "cta_max_words": 3, "total_max_words": 20}


def test_defaults_until_the_owner_saves(client):
    assert client.get("/api/settings/instant-checks").json() == DEFAULTS


# Criterion 4 (server half): a change is stored and applies everywhere the page loads it.
def test_changed_limits_are_persisted(client):
    new = {"hook_max_words": 5, "cta_max_words": 2, "total_max_words": 12}
    assert client.put("/api/settings/instant-checks", json=new).status_code == 200
    assert client.get("/api/settings/instant-checks").json() == new


def test_limits_must_be_integers_from_1_to_200(client):
    for bad in (0, 201, -3, 2.5, "x"):
        r = client.put("/api/settings/instant-checks", json={**DEFAULTS, "hook_max_words": bad})
        assert r.status_code == 422, bad
    assert client.get("/api/settings/instant-checks").json() == DEFAULTS
