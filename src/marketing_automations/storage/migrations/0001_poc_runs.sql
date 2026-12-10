CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    client TEXT NOT NULL,
    template TEXT NOT NULL,
    status TEXT NOT NULL,
    product_image TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS variations (
    run_id TEXT NOT NULL REFERENCES runs(id),
    idx INTEGER NOT NULL,
    headline TEXT NOT NULL,
    offer TEXT NOT NULL,
    cta TEXT NOT NULL,
    status TEXT NOT NULL,
    issues TEXT NOT NULL,
    image TEXT,
    PRIMARY KEY (run_id, idx)
);
