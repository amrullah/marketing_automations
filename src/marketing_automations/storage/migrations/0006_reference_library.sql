-- Shared library of scouted reference ads, and the link from a template to its reference (ADR 0007).
CREATE TABLE reference_ads (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_url TEXT,
    note TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
    content_hash TEXT NOT NULL,
    image_uri TEXT NOT NULL,
    ai_uri TEXT NOT NULL,
    thumb_uri TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_reference_ads_hash ON reference_ads(content_hash);
CREATE INDEX idx_reference_ads_created ON reference_ads(created_at);

CREATE TABLE reference_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL UNIQUE
);

CREATE TABLE reference_ad_tags (
    reference_id TEXT NOT NULL REFERENCES reference_ads(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES reference_tags(id),
    PRIMARY KEY (reference_id, tag_id)
);
CREATE INDEX idx_reference_ad_tags_tag ON reference_ad_tags(tag_id);

ALTER TABLE templates ADD COLUMN reference_id TEXT REFERENCES reference_ads(id);
CREATE INDEX idx_templates_reference ON templates(reference_id);
