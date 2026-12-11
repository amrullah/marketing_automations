-- Brands move from clients/<id>/brand.json into the database (ADR 0003 #1, #2).
CREATE TABLE brands (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft','active','retired')),
    current_revision_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE brand_revisions (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id),
    parent_id TEXT,
    source TEXT NOT NULL CHECK (source IN ('create','edit','restore','import','seed')),
    colors TEXT NOT NULL,
    fonts TEXT NOT NULL,
    logo_uri TEXT NOT NULL,
    reference_image_uri TEXT,
    reference_thumb_uri TEXT,
    extraction TEXT,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX idx_brand_revisions_brand ON brand_revisions(brand_id);
CREATE INDEX idx_ai_calls_brand ON ai_calls(brand_id);

-- Existing runs stay NULL ("unknown"): we cannot prove which brand values they used.
ALTER TABLE runs ADD COLUMN brand_revision_id TEXT;
