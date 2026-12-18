---
name: implement
description: Build a spec test-first. Marks the spec Accepted, agrees acceptance tests with the user, writes them first, then runs the TDD cycle (unit test, code) until all pass.
model: sonnet
disable-model-invocation: true
argument-hint: "<spec file> [adr file] [cross-cutting adr file...]"
---

# Implement a spec (test-driven)

Input: $ARGUMENTS

You build exactly what the spec and ADR say. The user approves the test plan before any
code is written. Follow CLAUDE.md throughout: tests run with
`uv run pytest --ignore=tests/test_live_smoke.py`; **never** run `-m live` tests (real AI calls,
cost money) without asking first; if a test fails, tell the user; **never edit a test to make it
pass without explicit approval** (a test written by this skill in this session may be fixed while
it is still wrong in its own right, say so when you do).

## Asking questions
Use `AskUserQuestion` for every choice (up to 4 per call, recommendation first labelled
"(Recommended)"). Wait for answers.

## 1. Resolve inputs
- Spec: from the arguments (else ask which spec in `docs/specs/` is `Draft`).
- ADR: the `Architecture:` link in the spec header. Cross-cutting ADRs: the ones linked from the
  spec or the ADR (`Builds on`). If any cannot be inferred, or several are plausible, ask.
- Read the spec and ADRs fully. Delegate code reading to the `Explore` agent with focused
  questions (existing modules, fakes in `tests/fakes.py`, `tests/conftest.py`, similar tests to
  copy style from). Read specific files yourself only when needed.
- If the spec status is already `Built`, stop and ask what the user wants.
- If an ADR is still `Proposed`, say so; it is accepted in step 2.

## 2. Plan the tests, confirm with the user
Map every spec acceptance criterion (and key decision with observable behaviour) to a test:
- **Acceptance tests**: black-box, through the public surface. Default: FastAPI `TestClient` with
  the existing fakes (no real AI). Use Playwright for criteria that are visual or need a
  browser (see `tests/test_preview_autofit.py` for the existing pattern). Name each by the criterion
  it proves.
- **Unit test areas**: the units the ADR implies (pure functions, services, repos), listed
  briefly; their individual tests are written later in the TDD loop.
- Anything in the spec that cannot be tested automatically, and any live-AI test you think is
  warranted (only proposed, never run without permission).

Present this plan compactly (table: criterion → test → level → file), then ask one question:
approve, or revise (the user can use "Other" to correct, add or drop). Repeat until approved.

On approval, **update statuses**: spec header `Status: Draft` → `Status: Accepted`, and each
linked ADR still `Proposed` → `Accepted` (keep other header text; in an ADR the line is
`- Status: ...`).

## 3. Acceptance tests first
Write the approved acceptance tests in `tests/`, following existing style and fixtures. Run only
them; confirm they **fail for the right reason** (missing feature, not a typo or import error
in the test). Fix test mistakes you introduced. Report the red state in a couple of lines.

## 4. TDD loop
For each unit of behaviour, smallest first:
1. Write a unit test; run it; see it fail for the right reason.
2. Write the minimum code in `src/` to pass it; run it.
3. Refactor if needed; run the whole suite to catch regressions.
Honour the ADR's design (modules, storage, interfaces, AI usage). If the ADR is wrong or silent
on something that matters, stop and ask rather than deciding; if the user's answer changes the
design, note it in the ADR (and in the spec if requirements change).
Keep AI calls behind the existing fakes in tests.

## 5. Finish
1. Run the full suite `uv run pytest --ignore=tests/test_live_smoke.py`. Report failures
   honestly; do not mark done while any fail.
2. If everything is green, set the spec header to `Status: Built`, and add notes on anything
   deferred or deviating from the ADR under the ADR's `Open points` if applicable.
3. Summarise: tests added (acceptance vs unit), files changed, anything not automated.
   Mention that a live-AI check exists or is advisable, and ask before running it.
4. Tell the user the next step: run `/commit`.
