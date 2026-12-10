CREATE TABLE templates (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    style TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft','active','retired')),
    head_revision_id TEXT,
    published_revision_id TEXT,
    reference_image_uri TEXT,
    reference_thumb_uri TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE template_revisions (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES templates(id),
    parent_id TEXT,
    source TEXT NOT NULL CHECK (source IN ('ai_create','ai_edit','ai_suggest','controls','import','seed')),
    html TEXT NOT NULL,
    css TEXT NOT NULL,
    settings TEXT NOT NULL,
    manifest TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX idx_revisions_template ON template_revisions(template_id);

CREATE TABLE ai_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    feature TEXT NOT NULL,
    template_id TEXT,
    revision_id TEXT,
    brand_id TEXT,
    requested_model TEXT NOT NULL,
    serving_models TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_write_5m_tokens INTEGER NOT NULL,
    cache_write_1h_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    prices TEXT NOT NULL,
    cost_micro_usd INTEGER NOT NULL,
    status TEXT NOT NULL,
    request_id TEXT
);
CREATE INDEX idx_ai_calls_template ON ai_calls(template_id);

-- Runs record template + published revision; variation values become JSON.
ALTER TABLE runs ADD COLUMN template_id TEXT;
ALTER TABLE runs ADD COLUMN revision_id TEXT;
UPDATE runs SET template_id = template;
-- Bare PoC filenames become media-relative URIs.
UPDATE runs SET product_image = 'runs/' || id || '/' || product_image WHERE product_image NOT LIKE 'runs/%';

CREATE TABLE variations_new (
    run_id TEXT NOT NULL REFERENCES runs(id),
    idx INTEGER NOT NULL,
    values_json TEXT NOT NULL,
    status TEXT NOT NULL,
    issues TEXT NOT NULL,
    image TEXT,
    PRIMARY KEY (run_id, idx)
);
INSERT INTO variations_new (run_id, idx, values_json, status, issues, image)
SELECT run_id, idx, json_object('headline', headline, 'offer', offer, 'cta', cta), status, issues,
       CASE WHEN image IS NULL THEN NULL ELSE 'runs/' || run_id || '/' || image END
FROM variations;
DROP TABLE variations;
ALTER TABLE variations_new RENAME TO variations;
