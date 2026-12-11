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
