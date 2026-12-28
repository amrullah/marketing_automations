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
docs/brainstormings for product-direction cycles
docs/improvements for improvements to built features

## Workflow
Each step runs in a fresh session; the doc it writes is the handoff to the next step.

New features:
- `/brainstorm`: product-direction cycle → task list in docs/brainstormings
- `/spec <task>`: one requirement spec per task → docs/specs
- `/adr <spec>`: architect trade-offs, user decides → docs/adrs
- `/implement <spec>`: tests first, then code

A problem in a built feature:
- `/improve <what went wrong>`: one problem → docs/improvements. Several unrelated problems or a new capability go to `/brainstorm`.
- `/adr <improvement>`: only if a technical choice is still open
- `/implement <improvement>`: tests first, then code

Both end with `/commit`.

- Verify by running tests. NEVER run Tests with real AI call for small changes. ALWAYS ask permission first.


## Commands
- Start server using: uv run uvicorn marketing_automations.api.app:get_app --factory
- Run tests using: uv run pytest --ignore=tests/test_live_smoke.py
- Tests with real AI call: uv run pytest -m live 
## Instructions
- Notify about a failing test. NEVER modify a test to make it pass without my explicit approval