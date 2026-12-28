"""Briefs, their rounds and first drafts (ADR 0012 #1, #7, ADR 0013 #5). Rules live in builder.drafts."""

import json
from contextlib import closing

from .database import Database
from .templates import _now, new_id

DESIGN_FIELDS = ("design_name", "html", "css", "settings", "manifest", "note")
_CANDIDATES = ("SELECT c.*, r.number AS round FROM template_draft_candidates c"
               " LEFT JOIN template_draft_rounds r ON r.id = c.round_id")
_CLEARED = ", ".join(f"{f} = NULL" for f in DESIGN_FIELDS)


def _candidate(row) -> dict:
    out = dict(row)
    for f in ("settings", "manifest"):
        out[f] = json.loads(out[f]) if out[f] else None
    return out


def _round(row) -> dict:
    return {**dict(row), **{f: json.loads(row[f]) for f in ("inputs", "tags_used", "tags_removed")}}


class DraftRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def _all(self, sql: str, args: tuple = ()) -> list:
        with closing(self._db.connect()) as conn:
            return conn.execute(sql, args).fetchall()

    def _write(self, sql: str, args: tuple = ()) -> None:
        with closing(self._db.connect()) as conn, conn:
            conn.execute(sql, args)

    def create_request(self, *, template_id: str, name: str | None, style: str,
                       reference_id: str | None = None, reference_image_uri: str | None = None,
                       reference_thumb_uri: str | None = None) -> None:
        self._write(
            "INSERT INTO template_draft_requests (template_id, name, style, reference_id, reference_image_uri,"
            " reference_thumb_uri, created_at) VALUES (?,?,?,?,?,?,?)",
            (template_id, name, style, reference_id, reference_image_uri, reference_thumb_uri, _now()))

    def add_round(self, template_id: str, *, inputs: dict, tags_used: list[str], tags_removed: list[str],
                  free_text: str, request_text: str) -> dict:
        """The brief's next round. It stays for good, as the record of what was asked."""
        rid = new_id()
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "INSERT INTO template_draft_rounds (id, template_id, number, inputs, tags_used, tags_removed, free_text,"
                " request_text, created_at) SELECT ?, ?, COALESCE(MAX(number), 0) + 1, ?, ?, ?, ?, ?, ?"
                " FROM template_draft_rounds WHERE template_id = ?",
                (rid, template_id, json.dumps(inputs), json.dumps(tags_used), json.dumps(tags_removed), free_text,
                 request_text, _now(), template_id))
        return self.round(rid)

    def round(self, round_id: str) -> dict:
        return _round(self._all("SELECT * FROM template_draft_rounds WHERE id = ?", (round_id,))[0])

    def rounds(self, template_id: str) -> list[dict]:
        """Oldest first."""
        return [_round(r) for r in self._all(
            "SELECT * FROM template_draft_rounds WHERE template_id = ? ORDER BY number", (template_id,))]

    def set_request_text(self, round_id: str, text: str) -> None:
        self._write("UPDATE template_draft_rounds SET request_text = ? WHERE id = ? AND request_text IS NULL",
                    (text, round_id))

    def add_candidates(self, template_id: str, round_id: str, choices: list[dict]) -> list[str]:
        ids = [new_id() for _ in choices]
        now = _now()
        with closing(self._db.connect()) as conn, conn:
            conn.executemany(
                "INSERT INTO template_draft_candidates (id, template_id, round_id, model_id, effort, status,"
                " created_at) VALUES (?,?,?,?,?,'running',?)",
                [(cid, template_id, round_id, c["model"], c["effort"], now) for cid, c in zip(ids, choices)])
        return ids

    def request(self, template_id: str) -> dict | None:
        rows = self._all("SELECT * FROM template_draft_requests WHERE template_id = ? AND discarded_at IS NULL",
                         (template_id,))
        return dict(rows[0]) if rows else None

    def unfinished(self) -> list[str]:
        """Briefs with no kept draft, newest first."""
        return [r["template_id"] for r in self._all(
            "SELECT template_id FROM template_draft_requests WHERE template_id NOT IN (SELECT id FROM templates)"
            " AND discarded_at IS NULL ORDER BY created_at DESC, rowid DESC")]

    def candidates(self, template_id: str) -> list[dict]:
        return [_candidate(r) for r in self._all(
            f"{_CANDIDATES} WHERE c.template_id = ? ORDER BY c.rowid", (template_id,))]

    def candidate(self, candidate_id: str) -> dict | None:
        rows = self._all(f"{_CANDIDATES} WHERE c.id = ?", (candidate_id,))
        return _candidate(rows[0]) if rows else None

    def finish(self, candidate_id: str, *, design: dict | None, error: str | None, cost: int, duration_ms: int) -> None:
        """Record the outcome of a running draft. A draft that was failed or dropped meanwhile keeps that status."""
        values = [None] * len(DESIGN_FIELDS)
        if design:
            values = [json.dumps(design[f]) if f in ("settings", "manifest") else design[f] for f in DESIGN_FIELDS]
        money = (int(cost), getattr(cost, "up_to", False), getattr(cost, "estimated", False), duration_ms)
        with closing(self._db.connect()) as conn, conn:
            conn.execute(
                "UPDATE template_draft_candidates SET status = ?, error = ?, "
                + ", ".join(f"{f} = ?" for f in DESIGN_FIELDS)
                + " WHERE id = ? AND status = 'running'",
                ("ok" if design else "failed", error, *values, candidate_id))
            conn.execute("UPDATE template_draft_candidates SET cost_micro_usd = ?, cost_up_to = ?, cost_estimated = ?,"
                         " duration_ms = ? WHERE id = ?", (*money, candidate_id))

    def fail_running(self, error: str) -> None:
        self._write("UPDATE template_draft_candidates SET status = 'failed', error = ? WHERE status = 'running'", (error,))

    def set_kept(self, template_id: str, candidate_id: str) -> None:
        self._write("UPDATE template_draft_requests SET kept_candidate_id = ? WHERE template_id = ? AND saved_at IS NULL",
                    (candidate_id, template_id))

    def mark_saved(self, template_id: str) -> None:
        """The first save: fix the kept draft and forget every design."""
        self._close(template_id, "saved_at")

    def discard(self, template_id: str) -> None:
        self._close(template_id, "discarded_at")

    def _close(self, template_id: str, column: str) -> None:
        """No more drafts for this brief. The rows stay as the record of what each model did (#7)."""
        with closing(self._db.connect()) as conn, conn:
            cur = conn.execute(f"UPDATE template_draft_requests SET {column} = ? WHERE template_id = ? AND {column} IS NULL",
                               (_now(), template_id))
            if cur.rowcount:
                conn.execute(f"UPDATE template_draft_candidates SET {_CLEARED} WHERE template_id = ?", (template_id,))
                conn.execute("UPDATE template_draft_candidates SET status = 'dropped' WHERE template_id = ?"
                             " AND status = 'running'", (template_id,))

    def results(self) -> list[dict]:
        """Per model and effort. A comparison is the round of the draft kept at the first save, if at least two of its
        drafts were successful. Failed drafts count from every round (ADR 0013 #9)."""
        return [dict(r) for r in self._all(
            "WITH comparisons AS (SELECT kept.round_id, r.kept_candidate_id FROM template_draft_requests r"
            "  JOIN template_draft_candidates kept ON kept.id = r.kept_candidate_id"
            "  JOIN template_draft_candidates c ON c.round_id = kept.round_id"
            "  WHERE r.saved_at IS NOT NULL AND c.status = 'ok' GROUP BY kept.round_id HAVING COUNT(*) >= 2)"
            " SELECT c.model_id, c.effort,"
            "  COUNT(CASE WHEN c.status = 'ok' THEN x.round_id END) AS compared,"
            "  COUNT(CASE WHEN c.id = x.kept_candidate_id THEN 1 END) AS kept,"
            "  COUNT(CASE WHEN c.status = 'failed' THEN 1 END) AS failed,"
            "  CAST(ROUND(AVG(CASE WHEN c.status = 'ok' AND x.round_id IS NOT NULL THEN c.cost_micro_usd END))"
            "   AS INTEGER) AS cost,"
            "  MAX(CASE WHEN c.status = 'ok' AND x.round_id IS NOT NULL THEN c.cost_up_to ELSE 0 END) AS up_to,"
            "  MAX(CASE WHEN c.status = 'ok' AND x.round_id IS NOT NULL THEN c.cost_estimated ELSE 0 END)"
            "   AS estimated,"
            "  CAST(ROUND(AVG(CASE WHEN c.status = 'ok' AND x.round_id IS NOT NULL THEN c.duration_ms END))"
            "   AS INTEGER) AS duration_ms"
            " FROM template_draft_candidates c LEFT JOIN comparisons x ON x.round_id = c.round_id"
            " GROUP BY c.model_id, c.effort HAVING compared > 0 OR failed > 0 ORDER BY kept DESC, compared DESC,"
            "  c.model_id, c.effort")]
