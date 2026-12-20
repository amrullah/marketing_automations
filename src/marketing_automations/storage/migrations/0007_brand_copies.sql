-- Brand-specific template copies (ADR 0008). A NULL brand_id means a base template.
-- The two revision ids have no foreign key: pruning may delete those revisions (ADR 0004 #7).
ALTER TABLE templates ADD COLUMN brand_id TEXT REFERENCES brands(id);
ALTER TABLE templates ADD COLUMN base_template_id TEXT REFERENCES templates(id);
ALTER TABLE templates ADD COLUMN base_revision_id TEXT;
ALTER TABLE templates ADD COLUMN base_seen_revision_id TEXT;
CREATE INDEX idx_templates_brand ON templates(brand_id);
CREATE INDEX idx_templates_base ON templates(base_template_id);
