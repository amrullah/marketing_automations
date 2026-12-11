# ADR 0001: Architecture for the Creative Pattern Library PoC

- Status: Accepted
- Date: 2026-12-09
- Related spec: [creative-pattern-library-poc.md](../specs/creative-pattern-library-poc.md)

## Context

The PoC must prove that one fixed template (minimal product showcase) can turn a few content inputs
into finished, ready-to-post Pinespin images, deterministically and without LLM calls. The stack is
fixed by [CLAUDE.md](../../CLAUDE.md): Python 3.12, FastAPI, Playwright. The decisions below cover
what remained open. Each favours the smallest option that still proves the concept and does not
block adding more templates, sizes or clients later.

## Decisions

### 1. Templating: Jinja2 + HTML/CSS
Each template is a plain HTML file with Jinja2 placeholders, styled with CSS (Grid/Flexbox).
- **Why:** Standard, readable, and easy to reuse across aspect ratios. Escaping and conditionals are
  handled for us.
- **Rejected:** Python string replacement (gets messy, unsafe escaping); SVG (text wrapping and
  layout are harder).

### 2. Rendering: Playwright + Chromium, one browser per request
Playwright screenshots the populated HTML at 1080 × 1350. One Chromium instance is launched per
request and the variations render sequentially.
- **Why:** 2-3 images per submit does not justify parallelism or a job queue. Sequential rendering is
  simple and predictable.
- **Rejected:** Parallel rendering and a background queue (unneeded complexity at this scale).
- **Note:** The renderer must wait for fonts and images to load before capturing, and enforce a
  timeout.

### 3. Text fitting: CSS + JS shrink-to-fit in the browser
A small script inside the template reduces font size until the text fits its box, before the
screenshot is taken.
- **Why:** No extra libraries, and it uses the real browser layout engine.
- **Rejected:** Fixed character limits only (less flexible, needs tuning by eye).
- **Note:** Fitting has a minimum font size. If text still does not fit at that size, validation
  (decision 4) fails the render.

### 4. Validation: basic automated checks
After each render, check: output dimensions are exactly 1080 × 1350; text is not clipped or
overflowing; logo and product image loaded successfully. A failed variation is flagged as failed on
the results page rather than shown as if it were fine.
- **Why:** The PoC claims to be reliable and deterministic; silent bad output would undermine that.
- **Rejected:** No validation (eyeballing only).
- **Out of scope:** Contrast scoring and brand-colour checks (later).

### 5. Frontend: plain HTML + vanilla JavaScript + minimal CSS, over a FastAPI JSON API
FastAPI exposes a JSON API. A static page (no framework, no build step) calls it with `fetch`, and
renders the form and results page. FastAPI serves the static files.
- **Why:** Keeps the API cleanly separated from the UI, so a richer frontend or n8n can reuse the
  same API later, while avoiding any JS toolchain in the PoC.
- **Rejected:** Server-rendered Jinja2 pages (couples UI to backend); React/Vue (heavy setup for a
  PoC); Streamlit/Gradio (departs from the FastAPI stack).
- **Note:** The product image is uploaded as multipart form data; variations are submitted together
  in one request and the response lists each variation's status and image URL.

### 6. Storage: local filesystem + SQLite run history
Uploads and generated images are saved under a git-ignored `data/` directory, one subfolder per run.
A SQLite database records each run and each variation: inputs, status, validation result, file
paths, timestamps.
- **Why:** Files stay inspectable on disk, and run history makes earlier results revisitable and is
  a foundation for approvals later.
- **Rejected:** Filesystem only (no history); in-memory (results vanish on restart); PostgreSQL
  (unneeded for a single-user PoC).
- **Note:** Use the standard-library `sqlite3` module with a small repository layer, with no ORM
  in the PoC. Revisit if the schema grows.

### 7. Brand configuration: `brand.json` + assets folder per client
```
clients/pinespin/
  brand.json     # colours, font names, logo path
  fonts/
  assets/
```
The template reads brand values from this config; none are hard-coded in HTML/CSS. The request
names the client; the engine loads that client's config.
- **Why:** Adding a second client later requires configuration, not code changes. It matches the
  structure proposed in the brainstorm.
- **Rejected:** Hard-coding Pinespin into the template.
- **Note:** The PoC supports only Pinespin, but the brand config is validated (e.g. with Pydantic)
  so missing assets fail clearly at load time.

### 8. Testing: unit tests + one end-to-end render test
`pytest`. Unit tests cover brand-config loading, input validation and the validation checks. One
end-to-end test runs a real render and asserts the output image exists with the correct dimensions.
- **Why:** Proves rendering genuinely works, without a heavy test suite for a PoC.
- **Rejected:** Unit tests only (does not prove rendering); manual only (risky once more templates are
  added).

## Proposed layout

```
src/marketing_automations/
  api/          # FastAPI routes, request/response models
  engine/       # renderer, template loading, validation
  brand/        # brand.json loading and models
  storage/      # SQLite repository, file storage
  static/       # index.html, app.js, styles.css
templates/
  minimal_product/   # template.html, template.css
clients/
  pinespin/
data/                # git-ignored: uploads, outputs, runs.db
tests/
```

## Consequences

- Positive: Fully deterministic pipeline, no LLM cost, easy to add templates, sizes and clients.
  The API-first design lets the later agent or n8n call the engine directly.
- Negative: Chromium is a heavy runtime dependency. Shrink-to-fit logic lives in JS inside
  templates, so each new template must include it. SQLite is single-writer, which is fine for one
  user but must be revisited for multi-user use.
- Deferred: authentication, multiple output sizes, background jobs, ORM or migrations tooling,
  and the visual inspiration library.
