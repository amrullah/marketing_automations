-- Revision sources become a code-side list (ADR 0006 #4): rebuild template_revisions without the CHECK on `source`.
-- Nothing references template_revisions by foreign key, so a plain create / copy / drop / rename is safe.
CREATE TABLE template_revisions_new (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES templates(id),
    parent_id TEXT,
    source TEXT NOT NULL,
    html TEXT NOT NULL,
    css TEXT NOT NULL,
    settings TEXT NOT NULL,
    manifest TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
INSERT INTO template_revisions_new (id, template_id, parent_id, source, html, css, settings, manifest, note, created_at)
    SELECT id, template_id, parent_id, source, html, css, settings, manifest, note, created_at FROM template_revisions;
DROP TABLE template_revisions;
ALTER TABLE template_revisions_new RENAME TO template_revisions;
CREATE INDEX idx_revisions_template ON template_revisions(template_id);
