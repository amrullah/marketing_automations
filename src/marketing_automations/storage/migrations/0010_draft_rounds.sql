-- Rounds of first drafts (ADR 0013 #5, #9). Every existing brief becomes one with a single round.
CREATE TABLE template_draft_rounds (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES template_draft_requests(template_id),
    number INTEGER NOT NULL,           -- 1, 2, ... within the brief
    inputs TEXT NOT NULL,              -- JSON {input: option}; an input left to the AI is absent
    tags_used TEXT NOT NULL,           -- JSON list of reference tags
    tags_removed TEXT NOT NULL,        -- JSON list
    free_text TEXT NOT NULL,
    request_text TEXT,                 -- exactly what was sent; NULL for a round from before this table, until a retry
    created_at TEXT NOT NULL,
    UNIQUE (template_id, number)
);
ALTER TABLE template_draft_candidates ADD COLUMN round_id TEXT REFERENCES template_draft_rounds(id);

INSERT INTO template_draft_rounds (id, template_id, number, inputs, tags_used, tags_removed, free_text, created_at)
    SELECT lower(hex(randomblob(6))), template_id, 1, '{}', '[]', '[]', prompt, created_at FROM template_draft_requests;
UPDATE template_draft_candidates SET round_id =
    (SELECT r.id FROM template_draft_rounds r WHERE r.template_id = template_draft_candidates.template_id);
CREATE INDEX idx_draft_candidates_round ON template_draft_candidates(round_id);

ALTER TABLE template_draft_requests DROP COLUMN prompt;
