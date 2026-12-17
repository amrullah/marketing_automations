## Project purpose
This is a project consisting of automations that help a single person digital marketing agency to automate away time consuming or menial tasks.

Some intended automations include:

- Creative Generation from re-usable templates
- Creatives inspiration and retrieval (from sources like Pinterest or some stock image websites)
- Google Ads and Meta Ads Campaign Performance analysis and intelligence.

## Technology
- Python 3.12
- FastAPI
- Playwright

## Folder structure
src/ for code
tests/ for unit and integration tests.
docs/adrs for ADR
docs/specs for requirement specs

## Workflow
Each step runs in a fresh session; the doc it writes is the handoff to the next step.
- `/brainstorm`: product-direction cycle → task list in docs/brainstormings
- `/spec <task>`: one requirement spec per task → docs/specs
- `/adr <spec>`: architect trade-offs, user decides → docs/adrs
- based on requirement spec and adr write code and tests.
- Verify by running tests. NEVER run Tests with real AI call for small changes. ALWAYS ask permission first.


## Commands
- Start server using: uv run uvicorn marketing_automations.api.app:get_app --factory
- Run tests using: uv run pytest --ignore=tests/test_live_smoke.py
- Tests with real AI call: uv run pytest -m live 
## Instructions
- Notify about a failing test. NEVER modify a test to make it pass without my explicit approval