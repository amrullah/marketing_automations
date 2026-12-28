# Marketing Automations

A local web app for a one-person digital marketing agency. It turns a client's brand and a reusable
template into ready-to-post ad images, and takes the repetitive work out of setting up brands,
designing templates and checking copy.

Built so far: brand kits, an AI-assisted template builder and creative generation with live preview and
AI critique. Next: insights from Meta and Google Ads performance data.

## Video
[![Marketing Automations Demo](https://img.youtube.com/vi/Xf4UwP2Hz3w/0.jpg)](https://youtu.be/Xf4UwP2Hz3w "Marketing Automations")

## Flow
![From a new client to a ready-to-post creative](docs/diagrams/owner-journey.svg)

## Quick start

**With Claude Code (no terminal knowledge needed):** open Claude Code on your computer and say:

```text
Install Marketing Automations for me by reading https://raw.githubusercontent.com/amrullah/marketing_automations/main/llms.txt
```

**By hand:**

```bash
git clone <repo-url> && cd marketing_automations
uv sync                                    # Python 3.12 environment and dependencies
uv run playwright install chromium         # browser used to render images
echo "ANTHROPIC_API_KEY=sk-..." > .env     # optional: enables the AI features
uv run uvicorn marketing_automations.api.app:get_app --factory
```

Open <http://localhost:8000>. A starter brand (Pinespin) and template are loaded on first start.

## What it does

The pages follow the order you work in:

| Page | What you do there |
|---|---|
| **Brand Kits** `/brands` | Set up a client from one of their images. Colours are extracted without AI. Pick fonts from a curated list, or ask AI to suggest one. Add a logo. |
| **References** `/references` | Keep a shared library of ad references you scouted, to start templates from. |
| **Template Builder** `/builder` | Choose a mood, light, tone and more, and have the AI draft a template from a reference or a description. Compare models and rounds, keep the draft you like, then adjust it with controls, AI chat, or by dragging elements. A stress test checks that long text still fits before you publish. Make a **brand copy** when one client needs its own version. |
| **Generate** `/` | Write the copy and add a product photo. See a live preview and instant word-count checks, optionally get an AI critique and apply its suggestions, then generate the PNG. |
| **Settings** `/settings` | Word limits for the Generate checks, and snap and nudge distances for dragging in the builder. |

Every image upload offers **cleanup**: crop in the browser, then remove the background. That runs
on the local model, or on the free outside nobg service if you choose it.

## Design principles

- **AI only while designing.** Claude drafts templates, suggests fonts and critiques copy. Generating
  an image makes no AI call: it compiles the template, renders it in Chromium and checks the result,
  so the same input always gives the same image.
- **Templates are HTML/CSS under a contract.** The AI writes markup and CSS. The tool checks every AI
  round against the contract (named slots, colour and font roles) and rejects a round that breaks it.
- **Everything has history.** Templates, brands and creative drafts are revision trees with undo
  and redo. Generate always uses a template's *published* revision, so editing never changes output
  until you publish again.
- **AI costs are visible.** Every AI call is priced from the prices you approved and logged with its
  cost. **Check prices** on the Models and prices screen finds changes in two public price lists.

## Architecture

![System architecture](docs/diagrams/system-architecture.svg)

The browser pages are plain HTML with Preact and htm, with no build step. They call one FastAPI app.
`builder/` and `creatives/` both compile templates with `design/` and render with `rendering/`
(Playwright), and neither depends on the other. Only the builder, the font suggestion and the critique
go through `ai/`. Data is stored in SQLite, and files are kept in the git-ignored `data/` folder.

More diagrams in [docs/diagrams/](docs/diagrams/):

- [Generate a creative](docs/diagrams/generate-pipeline.svg): preview, critique, checks, render and failures
- [Data model](docs/diagrams/data-model.svg): tables and how they link
- [Template lifecycle](docs/diagrams/template-lifecycle.svg): draft, stress test, published, retired
- [Creative draft lifecycle](docs/diagrams/creative-draft-lifecycle.svg): open, generated, archived, edit a copy

## Tech stack

- **Python 3.12**, **FastAPI**, **Pydantic**, **Jinja2**
- **Playwright + Chromium**: renders templates to 1080 × 1350 PNGs and runs the stress test
- **SQLite**: numbered SQL migrations in `storage/migrations/`
- **Anthropic SDK**: Claude models, chosen per feature on the Settings page
- **OpenAI SDK**: the connection for OpenAI and DeepSeek models. They can be added and priced, but the AI
  features cannot use them yet
- **Pillow**; **rembg + BiRefNet-lite** for background removal
- **Preact + htm** and **Cropper.js** in the browser, vendored with no build step
- **uv** for the environment, **pytest** for tests

## Setup in detail

**Requirements:** Python 3.12+, [uv](https://docs.astral.sh/uv/) and Git. Developed and measured on
macOS (Apple Silicon). Other platforms should work but haven't been tested.

1. **Install dependencies:** `uv sync`. You don't need to create or activate a virtual environment,
   because `uv run` uses `.venv` automatically.
2. **Install the browser:** `uv run playwright install chromium`. Rendering, previews and the stress
   test all need it.
3. **AI credentials (optional):** put `ANTHROPIC_API_KEY=...` in a `.env` file in the project root,
   or sign in with `ant auth login`. Without credentials the AI features can't run, but controls,
   previews, saving and generating still work. Keys for other providers (`DEEPSEEK_API_KEY`,
   `OPENAI_API_KEY`) go in the same file. Restart the app after adding one.
4. **Background removal model (optional):** `uv run python scripts/fetch_cleanup_model.py`. It is a
   224 MB download, done once. It needs 5–10 GB of memory for a few seconds per image. Without it,
   only the outside nobg option is available.

Optional environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `MA_MODEL_OPUS`, `MA_MODEL_SONNET` | `claude-opus-5-5`, `claude-sonnet-5-5` | Models used by the AI features until you first save them on the Settings page |
| `MA_EFFORT_CREATE`, `_SUGGEST`, `_EDIT`, `_CRITIQUE`, `_FONT_SUGGEST` | per feature | Effort level per AI feature, until you first save them on the Settings page |
| `LOG_LEVEL` | `INFO` | Log verbosity |
| `MARKETING_AUTOMATIONS_ROOT` | repo root | Where `data/` and `prices.toml` (starting prices) are looked up |
| `MARKETING_AUTOMATIONS_MEDIA_ROOT` | `<root>/data` | Where uploaded and generated files go |

## Data and backups

Brands, templates, references, drafts, generated images, added models and approved prices are stored in
`data/` (SQLite database and media files). This folder is git-ignored, so use **Export** on the Brand Kits and Template Builder
pages to back up brands and templates. Models and prices have no export: copy `data/runs.db`. On first start, the starter brand and template are imported from
`src/marketing_automations/seeds/`.

## Useful scripts

```bash
uv run python scripts/try_extraction.py path/to/images report.html   # try colour extraction (HTML report, no AI)
uv run python scripts/fetch_cleanup_model.py                         # download the background removal model
uv run python scripts/fetch_fonts.py                                 # refresh the curated fonts (already committed)
uv run python scripts/demo_video.py                                  # record a ~1 min demo video (fake AI; --real-ai costs money)
```

API docs: <http://localhost:8000/docs> (Swagger) and <http://localhost:8000/redoc>.

## Tests

```bash
uv run pytest --ignore=tests/test_live_smoke.py   # normal run: no AI calls, no model, free
uv run pytest -m local_model                      # real background removal model (free, needs the model file)
uv run pytest -m live                             # real AI provider calls: costs money
```

`live` and `local_model` tests are excluded by default (see `pyproject.toml`). Tests are in one
flat `tests/` folder, and `tests/fakes.py` holds the fake AI backend and fake removers.

## Project structure

```
marketing_automations/
├── src/marketing_automations/
│   ├── api/           # FastAPI app factory and routers (builder, brands, creatives, references, images)
│   ├── builder/       # Template Builder: AI rounds, stress test, publish, brand copies, import/export
│   ├── creatives/     # Generate page: drafts, critique, apply suggestions, create_run
│   ├── design/        # Template core: compiler, contract, fields, colours, fonts, fit.js
│   ├── rendering/     # Playwright renderer and render checks (shared by builder and creatives)
│   ├── brand/         # Brand kits: colour extraction, fonts, logo, revisions
│   ├── cleanup/       # Background removal (local model, nobg service)
│   ├── ai/            # Priced, validated, logged AI calls; one adapter per API format; model per feature
│   ├── catalogue/     # AI providers, models, approved prices, price checks
│   ├── costs/         # Cost calculation and AI call log
│   ├── storage/       # SQLite repositories and migrations
│   ├── static/        # Browser pages (Preact + htm, vendored libraries)
│   ├── seeds/         # Starter brand and template
│   └── fonts/         # Curated OFL fonts and catalogue
├── tests/             # Unit and integration tests (flat), fakes.py
├── scripts/           # Model and font download, colour extraction report
├── docs/
│   ├── brainstormings/  # Product direction per cycle
│   ├── specs/           # Requirement specs, one per task
│   ├── adrs/            # Architecture decision records
│   └── diagrams/        # Diagram SVGs and their archify sources
├── prices.toml        # Starting prices, read only on first start
└── CLAUDE.md          # Project guidelines for Claude Code
```

## Design decisions

| ADR | Decision |
|---|---|
| [0001](docs/adrs/0001-creative-pattern-library-poc-architecture.md) | HTML/CSS templates rendered by Playwright, with text that shrinks to fit |
| [0002](docs/adrs/0002-template-builder-architecture.md) | Template Builder: AI-written templates under a contract, revisions, cost tracking |
| [0003](docs/adrs/0003-brand-kit-extraction-architecture.md) | Brand kits: colour extraction without AI, curated fonts, brand revisions |
| [0004](docs/adrs/0004-undo-and-edit-history.md) | Undo and redo for templates, brand copies and creative drafts |
| [0005](docs/adrs/0005-generate-page-preview-and-critique.md) | Generate page: live preview, instant checks, AI critique |
| [0006](docs/adrs/0006-template-builder-drag-and-resize.md) | Drag to move and resize template elements |
| [0007](docs/adrs/0007-reference-library.md) | Shared reference library |
| [0008](docs/adrs/0008-brand-template-copies.md) | Brand-specific template copies |
| [0009](docs/adrs/0009-split-engine-package.md) | Split `engine/` into `rendering/` and `creatives/` |
| [0010](docs/adrs/0010-image-cleanup.md) | Image cleanup: crop in the browser, background removal on the backend |
| [0011](docs/adrs/0011-ai-model-catalogue.md) | AI model catalogue: providers, models and approved prices, edited in the UI |
| [0012](docs/adrs/0012-template-model-choice.md) | Model choice for template layouts, with drafts side by side |
| [0013](docs/adrs/0013-guided-template-prompting.md) | Guided template prompting: inputs, tags, wording check, rounds and tone |

The matching specs are in [docs/specs/](docs/specs/).

## How new work is planned

Each piece of work goes through three Claude Code commands, each in a fresh session. The document
each one writes is the handoff to the next.

```
/brainstorm  →  /spec <task>  →  /adr <spec>  →  build and test
 (what next?)    (what exactly?)   (how?)
```

| Command | Role | Writes | Suggested model |
|---|---|---|---|
| `/brainstorm` | Product manager: critiques ideas, compares directions, settles a task list | `docs/brainstormings/YYYY-MM-DD-<topic>.md` | Opus |
| `/spec <task>` | Product manager for one task: users, main flow, edge cases, out of scope | `docs/specs/<name>.md` | Sonnet (Opus if ambiguous) |
| `/adr <spec>` | Architect: 2–3 options per decision; **waits for your choice each time** | `docs/adrs/NNNN-<title>.md` | Opus |

Then implement from the spec and ADR in a fresh session, and run the tests.

- Give `/brainstorm` real input: client complaints, things that cost you time, what you noticed using
  the tool. The next brainstorm reads only the previous one's **Carry-forward** section.
- Run `/spec` and `/adr` once per task. If tasks share a technical question, run `/adr` on that
  question first.
- Switch models with `/model`. If a command is missing from the slash menu, restart the session.
