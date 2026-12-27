-- AI providers, models, approved prices and models seen in the price lists (ADR 0011).
CREATE TABLE ai_providers (
    id TEXT PRIMARY KEY,               -- the provider's name in the price lists
    label TEXT NOT NULL,
    api_format TEXT NOT NULL CHECK (api_format IN ('anthropic','openai')),
    base_url TEXT,                     -- NULL: the SDK's own address
    api_key_env TEXT NOT NULL,         -- the name of the key variable, never the key
    enabled INTEGER NOT NULL DEFAULT 1,
    baseline_at TEXT,                  -- first check that recorded this provider's listed models
    updated_at TEXT NOT NULL
);

CREATE TABLE ai_models (
    id TEXT PRIMARY KEY,               -- the name sent to the API
    provider_id TEXT NOT NULL REFERENCES ai_providers(id),
    label TEXT NOT NULL,
    image_input INTEGER NOT NULL,
    strict_output INTEGER NOT NULL,
    effort_levels TEXT NOT NULL,       -- JSON list
    max_output_tokens INTEGER NOT NULL,
    fallback_model_id TEXT REFERENCES ai_models(id),
    accepted_names TEXT NOT NULL,      -- JSON list
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

-- Append-only: the newest row per model is the current price (USD per million tokens).
CREATE TABLE model_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id TEXT NOT NULL REFERENCES ai_models(id),
    input REAL NOT NULL,
    output REAL NOT NULL,
    cache_write_5m REAL NOT NULL,
    cache_write_1h REAL NOT NULL,
    cache_read REAL NOT NULL,
    peak_rate INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL CHECK (source IN ('seed','litellm','manual')),
    source_url TEXT,
    approved_at TEXT NOT NULL
);
CREATE INDEX idx_model_prices_model ON model_prices(model_id, id);

CREATE TABLE listed_models (
    provider_id TEXT NOT NULL REFERENCES ai_providers(id),
    name TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('seen','suggested','dismissed')),
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (provider_id, name)
);

ALTER TABLE ai_calls ADD COLUMN cost_estimated INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ai_calls ADD COLUMN cost_up_to INTEGER NOT NULL DEFAULT 0;
