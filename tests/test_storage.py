from marketing_automations.storage.db import RunRecord, RunRepository, VariationRecord


def _run(run_id: str, created: str) -> RunRecord:
    return RunRecord(
        id=run_id,
        client="wineskin",
        template="minimal_product",
        status="partial",
        product_image="product.png",
        created_at=created,
        variations=[
            VariationRecord(1, "H1", "O1", "Shop Now", "passed", [], "variation_1.png"),
            VariationRecord(2, "H2", "", "Buy", "failed", ["Text overflow"], None),
        ],
    )


def test_roundtrip(tmp_path):
    repo = RunRepository(tmp_path / "db" / "runs.db")
    run = _run("r1", "2026-01-01T00:00:00+00:00")
    repo.save(run)
    assert repo.get("r1") == run


def test_get_missing_returns_none(tmp_path):
    assert RunRepository(tmp_path / "runs.db").get("nope") is None


def test_list_newest_first(tmp_path):
    repo = RunRepository(tmp_path / "runs.db")
    repo.save(_run("old", "2026-01-01T00:00:00+00:00"))
    repo.save(_run("new", "2026-02-01T00:00:00+00:00"))
    assert [r.id for r in repo.list()] == ["new", "old"]
