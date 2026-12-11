from marketing_automations.storage.database import Database
from marketing_automations.storage.db import RunRecord, RunRepository, VariationRecord


def _repo(path) -> RunRepository:
    return RunRepository(Database(path))


def _run(run_id: str, created: str) -> RunRecord:
    return RunRecord(
        id=run_id,
        client="pinespin",
        template_id="minimal_product",
        revision_id="rev1",
        status="partial",
        product_image=f"runs/{run_id}/product.png",
        created_at=created,
        variations=[
            VariationRecord(1, {"headline": "H1", "offer": "O1", "cta": "Shop Now"}, "passed", [], f"runs/{run_id}/variation_1.png"),
            VariationRecord(2, {"headline": "H2", "cta": "Buy"}, "failed", ["Text overflow"], None),
        ],
    )


def test_roundtrip(tmp_path):
    repo = _repo(tmp_path / "db" / "runs.db")
    run = _run("r1", "2026-01-01T00:00:00+00:00")
    repo.save(run)
    assert repo.get("r1") == run


def test_get_missing_returns_none(tmp_path):
    assert _repo(tmp_path / "runs.db").get("nope") is None


def test_list_newest_first(tmp_path):
    repo = _repo(tmp_path / "runs.db")
    repo.save(_run("old", "2026-01-01T00:00:00+00:00"))
    repo.save(_run("new", "2026-02-01T00:00:00+00:00"))
    assert [r.id for r in repo.list()] == ["new", "old"]
