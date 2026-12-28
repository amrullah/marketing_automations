-- A model and effort per AI action on a template, and the first drafts of a brief (ADR 0012 #1, #5, #7).
ALTER TABLE templates ADD COLUMN ai_choices TEXT;   -- JSON {feature: {model, effort}}; NULL: the Settings defaults

CREATE TABLE template_draft_requests (
    template_id TEXT PRIMARY KEY,      -- reserved for the template, which may not exist yet
    name TEXT,
    style TEXT NOT NULL,
    prompt TEXT NOT NULL,
    reference_id TEXT,
    reference_image_uri TEXT,
    reference_thumb_uri TEXT,
    kept_candidate_id TEXT,
    saved_at TEXT,                     -- the template's first save, which fixes the kept draft
    discarded_at TEXT,                 -- thrown away by the owner; its drafts still count in the model results
    created_at TEXT NOT NULL
);

-- One model's attempt. Kept for good as the record of comparisons; the design is cleared at the first save.
CREATE TABLE template_draft_candidates (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES template_draft_requests(template_id),
    model_id TEXT NOT NULL,
    effort TEXT,
    status TEXT NOT NULL CHECK (status IN ('running','ok','failed','dropped')),  -- dropped: unfinished when saved or discarded
    error TEXT,
    design_name TEXT,
    html TEXT,
    css TEXT,
    settings TEXT,
    manifest TEXT,
    note TEXT,
    cost_micro_usd INTEGER NOT NULL DEFAULT 0,
    cost_up_to INTEGER NOT NULL DEFAULT 0,
    cost_estimated INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_draft_candidates_template ON template_draft_candidates(template_id);
