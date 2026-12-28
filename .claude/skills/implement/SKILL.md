---
name: implement
description: Build a spec or improvement test-first. Marks it Accepted, agrees acceptance tests with the user, writes them first, then runs the TDD cycle (unit test, code) until all pass.
model: sonnet
disable-model-invocation: true
argument-hint: "<spec or improvement file> [adr file] [cross-cutting adr file...]"
---

# Implement a spec or improvement (test-driven)

Input: $ARGUMENTS

You build exactly what the requirement file and ADR say. The user approves the test plan before any
code is written. Follow CLAUDE.md throughout: tests run with
`uv run pytest --ignore=tests/test_live_smoke.py`; **never** run `-m live` tests (real AI calls,
cost money) without asking first; if a test fails, tell the user; **never edit a test to make it
pass without explicit approval** (a test written by this skill in this session may be fixed while
it is still wrong in its own right, say so when you do).

## Asking questions
Use `AskUserQuestion` for every choice (up to 4 per call, recommendation first labelled
"(Recommended)"). Wait for answers.

## 1. Resolve inputs
- **Requirement file**: the spec (`docs/specs/`) or improvement (`docs/improvements/`) named in the
  arguments (else ask which `Draft` one).
- **Improvement file**: it is the requirement. The specs under `Improves` are background: read them
  for the behaviour that must keep working, not as a list of things to build.
- ADRs: every one linked in the header's `Architecture:` entry. Cross-cutting ADRs: the ones linked
  from the requirement file or those ADRs (`Builds on`). "No new ADR" is fine. If any cannot be
  inferred, or several are plausible, ask.
- An improvement may change a rule of an earlier spec or ADR, as its header says. For those rules
  the improvement wins. Any other contradiction: stop and ask.
- Read the requirement file and ADRs fully. Delegate code reading to the `Explore` agent with focused
  questions (existing modules, fakes in `tests/fakes.py`, `tests/conftest.py`, similar tests to
  copy style from). Read specific files yourself only when needed.
- If the requirement file's status is already `Built`, stop and ask what the user wants. The specs an
  improvement improves are expected to be `Built`.
- If an ADR is still `Proposed`, say so; it is accepted in step 2.

## 2. Plan the tests, confirm with the user
Map every acceptance criterion of the requirement file (and each key decision with observable
behaviour) to a test. For an improvement, also cover the edge cases under `Tasks` and `Decisions`,
and cite criteria by their numbers. Build nothing listed under `Out of scope` or `Parked`.
- **Acceptance tests**: black-box, through the public surface. Default: FastAPI `TestClient` with
  the existing fakes (no real AI). Use Playwright for criteria that are visual or need a
  browser (see `tests/test_preview_autofit.py` for the existing pattern). Name each by the criterion
  it proves.
- **Unit test areas**: the units the ADR implies (pure functions, services, repos), listed
  briefly; their individual tests are written later in the TDD loop.
- **Existing tests that will need changing** because they assert behaviour being replaced: name
  each, with the criterion that replaces it. Approving the plan approves those edits, and no others.
- Anything in the requirement file that cannot be tested automatically, and any live-AI test you think is
  warranted (only proposed, never run without permission).

Present this plan compactly (table: criterion → test → level → file), then ask one question:
approve, or revise (the user can use "Other" to correct, add or drop). Repeat until approved.

On approval, **update statuses**: requirement file header `Status: Draft` → `Status: Accepted`, and each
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
design, note it in the ADR (and in the requirement file if requirements change).
Keep AI calls behind the existing fakes in tests.

## 5. Finish
1. Run the full suite `uv run pytest --ignore=tests/test_live_smoke.py`. Report failures
   honestly; do not mark done while any fail.
2. If everything is green, set the requirement file's header to `Status: Built`, and add notes on
   anything deferred or deviating from the ADR under the ADR's `Open points` if applicable.
   For an improvement, add `Changed by: [<improvement>](<path>)` to the header of each spec under
   `Improves` and each ADR whose rule it changed (in an ADR, a `- Changed by:` line). Leave their
   body text as it is.
3. Summarise: tests added (acceptance vs unit), files changed, anything not automated.
   If the requirement file lists a live check, or one is otherwise advisable, describe it and ask
   before running it.
4. Tell the user the next step: run `/commit`.
