# Marketing Automations

## 1. What is it & Purpose

**marketing_automations** is an automation suite designed for single-person digital marketing agencies. It streamlines time-consuming and repetitive tasks—from creative generation to campaign analysis—so you can focus on strategy and results.

The goal is simple: automate the menial work and amplify your creative capacity.

## 2. Features & Use Cases Implemented

Currently implemented automations:

- **Template Builder & Brand Kit** — Create, store, and manage reusable creative templates with brand-specific customizations. Set up once, reuse infinitely.
- **Creative Patterns Library** — A proof-of-concept system for organizing and retrieving creative patterns and inspirations from various sources.

Planned automations (in progress):
- Creatives inspiration and retrieval from Pinterest, stock image sites, and other visual sources
- Google Ads & Meta Ads campaign performance analysis and intelligence
- Automated creative generation from templates with dynamic content injection

## 3. Tech Stack

- **Python 3.12** — Core language
- **FastAPI** — REST API framework for automation endpoints and control
- **Playwright** — Browser automation for web scraping, visual testing, and content retrieval
- **pytest** — Testing framework (unit and integration tests)

## 4. Prerequisites & Requirements

- **Python 3.12** or higher
- **uv** — Python package manager and project runner
- **Git** — For version control
- Supported OS: Linux, macOS, Windows (WSL2)

## 5. Installation & Setup

### Clone the repository
```bash
git clone <repo-url>
cd marketing_automations
```

### Create a virtual environment
```bash
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### Install dependencies
```bash
uv sync
```

### Download the background removal model
Used by **Remove background** when an image is uploaded. It runs on your machine: 224 MB to download once,
and 5–10 GB of memory for a few seconds per image. Without it, everything else still works.
```bash
uv run python scripts/fetch_cleanup_model.py
```
To test it on this machine: `uv run pytest -m local_model` (free, not part of the normal test run).

### Environment configuration
Create a `.env` file in the project root:
```
ANTHROPIC_API_KEY=your_api_key_here
```

## 6. Running the App

Start the FastAPI server:
```bash
uv run uvicorn marketing_automations.api.app:get_app --factory
```

The API will be available at `http://localhost:8000`. Pages:
- `/` — generate images from a template and a brand
- `/builder` — Template Builder
- `/brands` — Brand Kits (colours from one client image, curated fonts, logo)

Brands and templates live in the git-ignored `data/` folder; use each page's **Export** to back them up.
The starter brand (Pinespin) and template are imported from `src/marketing_automations/seeds/` on first start.

To try colour extraction on your own images (local HTML report, no AI):
```bash
uv run python scripts/try_extraction.py path/to/images report.html
```

Access API documentation:
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

## 7. Running Tests

### Run all tests
```bash
pytest
```

### Run with coverage
```bash
pytest --cov=src tests/
```

### Run specific test file
```bash
pytest tests/test_specific.py -v
```

## 8. Project Structure

```
marketing_automations/
├── src/                      # Main application code
│   ├── main.py              # FastAPI app entry point
│   ├── automations/         # Automation modules
│   │   ├── templates/       # Template builder & brand kit
│   │   ├── creatives/       # Creative generation & patterns
│   │   └── ads_analysis/    # Ads performance analysis (future)
│   ├── models/              # Data models & schemas
│   ├── utils/               # Shared utilities
│   └── config.py            # Configuration management
├── tests/                    # Unit & integration tests
│   ├── unit/                # Unit tests
│   ├── integration/         # Integration tests
│   └── conftest.py          # pytest fixtures & setup
├── docs/                     # Documentation
│   ├── adrs/                # Architecture decision records
│   ├── specs/               # Requirement specifications
│   └── diagrams/            # Architecture & flow diagrams
├── pyproject.toml           # Project configuration & dependencies
├── .env.example             # Environment variables template
├── .gitignore               # Git ignore rules
├── CLAUDE.md                # Project guidelines for Claude
└── README.md                # This file
```

## 9. Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     Client / User Interface                 │
│           (HTTP Requests via Swagger/CLI/External)          │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                    FastAPI Backend                          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │            API Endpoints & Routing                   │   │
│  │  /templates, /creatives, /ads, /analysis, etc.       │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────────────┬──────────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
┌───────▼────────┐  ┌──────▼──────┐  ┌────────▼─────────┐
│  Automation    │  │  Playwright │  │  Data Models &   │
│  Modules       │  │  Browser    │  │  Validation      │
│                │  │  Automation │  │                  │
│ • Templates    │  │             │  │  • Pydantic      │
│ • Creatives    │  │ • Scraping  │  │    Schemas       │
│ • Ads Analysis │  │ • Testing   │  │  • Business      │
│                │  │ • Visual    │  │    Logic         │
└────────────────┘  │   Content   │  └──────────────────┘
                    └─────────────┘
                           │
        ┌──────────────────┴──────────────────┐
        │                                     │
┌───────▼──────────┐             ┌────────────▼──────┐
│  Local Storage   │             │  External APIs    │
│                  │             │                   │
│ • File System    │             │ • Pinterest       │
│ • JSON/YAML      │             │ • Stock Sites     │
│ • Cache          │             │ • Google Ads API  │
│                  │             │ • Meta Ads API    │
└──────────────────┘             └───────────────────┘
```

**Data Flow:**
1. **User** sends automation request via API or CLI
2. **FastAPI** routes request to appropriate automation module
3. **Automation Module** processes request, may invoke Playwright for web tasks
4. **Data** is validated via Pydantic models
5. **Result** is stored locally or returned to user
6. External APIs are queried for inspiration/performance data as needed

## 10. Planning Workflow (Claude Code Skills)

New work goes through three commands, in this order. Run each one in a **fresh session** (or after `/clear`). The document each command writes is the handoff to the next, so nothing else needs to carry over. Switch model with `/model` before running each command.

```
/brainstorm  →  /spec <task>  →  /adr <spec>  →  build and test
 (what next?)    (what exactly?)   (how?)
```

Repeat `/spec` and `/adr` once per task from the brainstorm. If tasks share a technical question, run `/adr` for it first, before their specs.

### `/brainstorm`: choose what to build next
- **Recommended model:** Opus 5.5. This step relies on judgment more than any other (critiquing ideas, comparing directions), and the context stays small because it doesn't read code.
- **What it does:** acts as a product manager. It asks clarifying questions, critiques your ideas, offers 2–3 directions, and helps you settle a task list. It saves everything to `docs/brainstormings/YYYY-MM-DD-<topic>.md`. The file records the discussion, the alternatives you rejected and why, the final tasks, and a short Carry-forward summary.
- **Why:** to decide the direction in one focused sitting, without code or architecture details crowding the conversation. The next cycle reads only the Carry-forward summary, so cycles stay cheap.
- **What to give it:** real-world input such as customer complaints, things that cost you time, and what you saw while using the tool. Paste it after the command or type it when asked.

### `/spec <task>`: define one task
- **Recommended model:** Sonnet 5.5. The work is structured (ask questions, then write in an existing format). Switch to Opus if the task is ambiguous or touches several features.
- **What it does:** acts as a product manager for a single task from the brainstorm. It asks questions about who uses the feature, the main flow, edge cases and what is out of scope. It writes `docs/specs/<name>.md` and links it in the brainstorm's task table. Technical unknowns are listed for the next step, not answered.
- **Why:** to fix *what* is being built and how you'll know it works, before anyone decides *how*.
- **What to give it:** a task name or number from the latest brainstorm, for example `/spec 2` or `/spec brand font overflow check`. Be ready to answer questions about users, frequency and edge cases.

### `/adr <spec>`: decide how to build it
- **Recommended model:** Opus 5.5. A wrong architecture decision is the most expensive mistake in this workflow, and good trade-off analysis needs to catch interactions with earlier ADRs.
- **What it does:** acts as a software architect. It lists the decisions the spec needs, then offers 2–3 options for each with pros, cons, cost and a recommendation. **It waits for your choice each time.** It writes `docs/adrs/NNNN-<title>.md` only after you've decided everything. It uses the Explore agent to search the code, so file contents stay out of the conversation.
- **Why:** so technical trade-offs are weighed separately from product thinking, and so you make every decision.
- **What to give it:** the spec file, for example `/adr docs/specs/my-feature.md`. It also accepts a technical question that several tasks share (flagged "needs cross-cutting ADR" in the brainstorm).

### Then build
Implement from the spec and ADR in a fresh session, and run the tests as described in CLAUDE.md.

### Good to know
- All three commands run only when you type them, so they cost nothing in other sessions.
- Rough context size: a brainstorm 30–60k tokens, a spec 10–25k, an ADR 25–60k.
- If a command doesn't appear in the slash menu, restart the Claude Code session.
