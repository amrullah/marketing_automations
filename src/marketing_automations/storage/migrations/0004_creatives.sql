-- Draft creatives, their revision tree, AI reviews and kept/undone records (ADR 0004 #4-#6, ADR 0005).
CREATE TABLE creatives (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL,
    template_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open','generated','archived')),
    head_revision_id TEXT,
    copied_from_id TEXT,
    run_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_creatives_status_updated ON creatives(status, updated_at);

CREATE TABLE creative_revisions (
    id TEXT PRIMARY KEY,
    creative_id TEXT NOT NULL REFERENCES creatives(id),
    parent_id TEXT,
    source TEXT NOT NULL CHECK (source IN ('create','edit','apply','copy')),
    values_json TEXT NOT NULL,
    product_image_uri TEXT,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX idx_creative_revisions_creative ON creative_revisions(creative_id);
CREATE INDEX idx_creative_revisions_parent ON creative_revisions(parent_id);

CREATE TABLE creative_reviews (
    id TEXT PRIMARY KEY,
    creative_id TEXT NOT NULL REFERENCES creatives(id),
    creative_revision_id TEXT NOT NULL,
    ai_call_id INTEGER,
    status TEXT NOT NULL CHECK (status IN ('ok','failed')),
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_creative_reviews_creative ON creative_reviews(creative_id);

CREATE TABLE critique_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creative_id TEXT NOT NULL REFERENCES creatives(id),
    run_id TEXT NOT NULL,
    ai_call_id INTEGER,
    field TEXT NOT NULL,
    before TEXT NOT NULL,
    suggested TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('kept','undone','edited_after_apply')),
    created_at TEXT NOT NULL
);

CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Existing runs and calls stay NULL: they did not come from a draft.
ALTER TABLE runs ADD COLUMN creative_revision_id TEXT;
ALTER TABLE ai_calls ADD COLUMN creative_id TEXT;
ALTER TABLE ai_calls ADD COLUMN creative_revision_id TEXT;
CREATE INDEX idx_ai_calls_creative ON ai_calls(creative_id);
