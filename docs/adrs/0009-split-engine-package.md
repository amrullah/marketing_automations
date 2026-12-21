# ADR 0009: Split the `engine` Package into `rendering` and `creatives`

- Status: Accepted
- Date: 2026-12-21
- Related spec: N/A. This is purely a refactor with no intended behaviour change, so no spec is attached.
- Builds on: [ADR 0001](0001-creative-pattern-library-poc-architecture.md) (proposed layout),
  [ADR 0005](0005-generate-page-preview-and-critique.md) (Generate page, #1 shared compile)

## Context

`engine/` came with the PoC and held everything needed to turn inputs into an image. `creatives/` was
added later for drafts and AI review on the Generate page. By then `engine/` mixed two kinds of code:

- **Shared:** the Playwright renderer and the render checks, which the Template Builder also uses for
  its stress test.
- **Creative generation only:** `create_run`, the HTML composition and the form values.

The name had also become unclear next to `design/`, which holds the template design engine. The check
that a template is active and published existed twice, in `create_run` and in `CreativeService`.

## Decisions

### 1. Split `engine/` by who uses it
We decided to remove `engine/` and move its modules unchanged, apart from imports and decision 2:

| Before | After |
|---|---|
| `engine/renderer.py` | `rendering/renderer.py` |
| `engine/validation.py` | `rendering/validation.py` |
| `engine/service.py` | `creatives/generate.py` |
| `engine/compose.py` | `creatives/compose.py` |
| `engine/values.py` | `creatives/values.py` |

- **Why:** Code used only to generate creatives now sits with creatives. `builder` and `creatives` both
  depend on `rendering`, and neither depends on the other.
- **Rejected:** Merging all of `engine/` into one `creative_generator` package. The builder would have to
  import from creative generation just to stress-test a template.
- **Rejected:** Renaming `creatives/`. It also covers drafts, reviews and undo, and it matches
  `api/creatives.py` and `storage/creatives.py`.

### 2. One shared check for a usable template
We decided to replace the two copies of the check with `published_revision` in `creatives/generate.py`.
- **Why:** The two copies could drift apart. The error messages are unchanged.

### 3. Keep `create_run` in its own module
We decided to keep `create_run` in `generate.py`, not inside `CreativeService`.
- **Why:** It is deterministic, makes no AI calls, and the API also calls it directly without a draft.

## What changes from earlier ADRs

Both ADRs stay accepted and are not edited. Only these locations are out of date:

- **[ADR 0001](0001-creative-pattern-library-poc-architecture.md), "Proposed layout":** `engine/` no longer
  exists; the table above replaces that entry. The deterministic pipeline and the API-first design still
  hold.
- **[ADR 0005](0005-generate-page-preview-and-critique.md), "Context":** `engine/service.py:create_run` is now
  `creatives/generate.py:create_run`, and `engine/renderer.py` is now `rendering/renderer.py`. Decision #1
  still holds: preview and generation share one compile function, now in `creatives/compose.py`.

## Consequences

- **Positive:** Package names say what they contain, and the template check lives in one place. All 389
  non-live tests pass, with only import lines changed in 8 test files. The live AI tests were not run.
- **Negative:** Older ADRs mention paths that no longer exist. Any code outside this repo that imports
  `marketing_automations.engine` would break, because we left no re-exports behind.
- **Deferred:** None.
