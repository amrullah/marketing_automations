# ADR 0004: Undo and Edit History for Templates, Brand Copies and Creatives

- Status: Accepted
- Date: 2026-12-17
- Related spec: N/A (cross-cutting, from
  [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md),
  "Needs cross-cutting ADR")
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#8 storage, revisions, undo),
  [ADR 0003](0003-brand-kit-extraction-architecture.md) (#2 brand revisions)

## Context
Three tasks in this cycle need undo:
- **Task 1:** applying the AI critique's copy suggestions on the Generate page.
- **Task 2:** moving and resizing template elements by dragging in Template Builder.
- **Task 4:** editing brand-specific copies of templates.

The brainstorm asked for this to be settled before those tasks are specced.

What exists today:
- **Templates** have a revision tree (ADR 0002 #8). `template_revisions` rows are immutable, and
  every change creates a child of the head. **Undo** moves `head_revision_id` to the parent. The
  History list can jump to any revision (`/goto`). Generation uses `published_revision_id`.
  Nothing is ever deleted. There is no **Redo**.
- **Brands** have history and restore but no undo (ADR 0003 #2). This ADR does not change that.
- **Creatives** exist only as generated `runs` and `variations`, with the copy in
  `variations.values_json`. While the owner fills in the Generate form, the copy lives only in the
  browser. The Generate page is plain JavaScript; Template Builder and Brand Kits use Preact + htm.

Volume: 10–15 creatives and 3–5 templates a week, with two clients.

### Product decisions settled while drafting this ADR
These change the requirements for tasks 1, 2 and 4. Their specs must start from them.
- **Creatives become saved drafts** before generation (decisions 4 and 5). A draft survives a
  reload and has undo and redo. Generating closes the draft. Further tweaks start a new draft
  copied from it. This makes task 1 larger than the M estimated in the brainstorm.
- **Template history is capped** (decision 7). Only the latest 100 revisions of a template are
  kept, plus the protected ones. This replaces "nothing is lost" from ADR 0002 #8. Undo can reach
  back about 100 steps.
- **Whether critique suggestions are kept is recorded** when a creative is generated (decision 6).

## Decisions

### 1. Drag and resize: one template revision per gesture
- When the pointer is released after a move or resize, we create one revision with the new source
  `drag`. One undo reverses exactly one gesture.
- Arrow-key nudges are grouped into one revision after 1 s idle, the same rule that sliders follow
  (ADR 0002 #8).
- How a drag writes position and size into the template (settings layer or CSS) is decided by
  task 2's ADR, not here.
- **Why:** undo then matches what the owner did. It reuses the existing model and needs no second
  undo system. The extra rows (tens per template) cost almost nothing in SQLite.
- **Rejected:**
  - *Grouping drags by idle time:* one undo could reverse several moves, exactly where precision
    matters.
  - *Staging drags in the browser and committing on "Apply layout":* it means two undo systems on
    one page, and unapplied drags are lost on reload.

### 2. Redo: move the head to its newest child
- A new endpoint, `POST /templates/{tid}/redo`, moves `head_revision_id` to the **newest child**
  of the current head, by `created_at`. When the head has no children it returns "nothing to redo".
- After undo followed by a new edit, the newest child is the new edit, so redo follows the current
  line of work. Older branches stay reachable through History (`/goto`).
- **Keyboard:** Cmd/Ctrl+Z is undo, and Shift+Cmd/Ctrl+Z is redo. Both are ignored while focus is
  in a text input, textarea or the chat box, so text fields keep their native undo.
- The same rules apply to draft creatives (decision 5).
- **Why:** redo survives a reload, the server stays the single source of truth, and the change is
  small.
- **Rejected:**
  - *A redo stack in the browser:* it's lost on reload, and it's a second source of truth next to
    the server's head.
  - *No redo, only an undo shortcut:* people who drag elements expect redo.

### 3. Brand copies are template rows
- **Migration:** `templates` gains three nullable columns:
  - `brand_id`: the brand the copy belongs to; `NULL` for a base template.
  - `base_template_id`: the template the copy was made from.
  - `base_revision_id`: the published base revision it was copied from.
- **Creating a copy** works like Duplicate (ADR 0002 #8), using the base's published revision. The
  copy starts as a draft and must be saved, which runs the stress test, before it appears on
  Generate.
- A copy has its own revision tree. It gets undo, redo, History, publish, stress test, export and
  cost tracking without new code.
- **"Base has changed" note:** shown when the base's `published_revision_id` ≠ the copy's
  `base_revision_id`. Copies are never changed automatically, as agreed in the brainstorm.
- **Where copies are listed** (the Generate list per brand, the Template Builder list) is for task
  4's spec.
- **Why:** this is the least code, and every future template feature (drag, for example) works on
  copies too.
- **Rejected:**
  - *An overlay of brand changes on top of the base's latest revision:* base changes would flow
    into copies automatically, which contradicts the agreed rule, and overlays clash with HTML the
    AI rewrote.
  - *Separate `brand_templates` tables with their own revisions:* they duplicate the revision, undo
    and publish code and every later template feature.

### 4. Creatives become saved drafts, closed on generate
- **New tables:**
  - `creatives`:
    - `id`, `brand_id`, `template_id`
    - status `open | generated | archived`
    - `head_revision_id`
    - `copied_from_id` (nullable)
    - `run_id` (nullable, set on generate)
    - `created_at`, `updated_at`
  - `creative_revisions`:
    - `id`, `creative_id`, `parent_id`
    - source `create | edit | apply | copy`
    - `values_json` (field → value, the same shape as `variations.values_json`)
    - `product_image_uri` (media-relative and content-addressed, as brand files are in ADR 0003 #1)
    - `note`, `created_at`
- **Created on first edit:** a draft is saved when the owner first changes anything after picking
  a brand and a template.
- **Closed on generate:**
  - Generate creates a run from the head revision.
  - `runs` gains `creative_revision_id` (nullable; `NULL` for older runs).
  - The draft's status becomes `generated` and the draft is read-only.
- **Editing a generated creative**, for example for a client tweak: **Edit a copy** creates a new
  `open` draft with source `copy` and `copied_from_id` set.
- **Why:** this was the owner's choice. A draft survives a reload, and its undo and redo work like
  the template's. Generated creatives stay an exact, unchangeable record of what was sent.
- **Rejected:**
  - *A browser-only undo stack on the Generate page* (recommended at first): no schema change and
    small, but lost on reload, and it adds a second kind of undo.
  - *Regenerating as runs on each apply:* it renders on every apply and gives no undo on the live
    preview.
  - *Drafts that stay open after generate:* fewer drafts, but a generated creative could then
    drift from the run it produced.
  - *Creating the draft only on the first critique:* the page would behave differently before and
    after the first review.

### 5. Draft revisions: applies plus grouped typing
- Each applied critique suggestion creates one revision with source `apply`. It can change several
  fields, and one undo reverses all of them.
- Typing is grouped into one revision with source `edit` per field, made on blur or after 1 s idle.
  This is the slider rule from ADR 0002 #8.
- Undo, redo and the shortcuts follow decision 2. Inside a focused text field, the browser's native
  undo applies.
- **Why:** undo covers everything the owner changed and survives a reload, consistent with
  templates. Revisions stay strictly immutable.
- **Rejected:** *revisions only for applies, with typing saved into the current revision in place:*
  undo could not reverse the owner's own typing, and revisions would no longer be immutable.

### 6. Kept or undone suggestions are recorded at generate
- **New table `critique_suggestions`:**
  - `id`, `creative_id`, `run_id`
  - `ai_call_id`: the review's cost row
  - `field`, `before`, `suggested`
  - `outcome`: `kept | undone | edited_after_apply`
  - `created_at`
- **Recording:** on generate, the server compares each applied suggestion with the head revision's
  values and writes one row per suggestion. Suggestions that were shown but never applied are not
  recorded.
- **Why:** the brainstorm lists "applied suggestions kept or undone" as the signal of whether the
  critique is useful. Recording at generate counts only what reached a creative. It needs one small
  table and no extra requests.
- **Rejected:**
  - *Sending every apply and undo to the server as it happens:* chattier, and draft revisions
    already hold that history.
  - *Not recording anything yet:* the watch item would have no data.
- **Accepted risk:** reviews of drafts that are never generated are not counted. Their cost is
  still logged in `ai_calls`.

### 7. Template history keeps the latest 100 revisions, with protected exceptions
- **Scope:** per template, which includes brand copies (decision 3). Draft creatives and brands are
  not pruned.
- **What is kept:** the 100 newest revisions by `created_at`, plus three kinds of protected
  revision:
  - the head
  - the published revision
  - any revision that a run points to (`runs.revision_id`)

  Protected revisions don't count toward the 100.
- **Deleting a revision:**
  - Children of a deleted revision are re-pointed to their nearest surviving ancestor, or to
    `NULL`.
  - `ai_calls.revision_id` is set to `NULL`. The cost stays attributed to the template.
  - Undo stops ("nothing to undo") when the head's parent is `NULL`.
- **Brand copy bases:** a copy's `base_revision_id` is not protected. The "base has changed" note
  only compares ids and still works when that base revision is gone.
- **Why:** it was the owner's choice to bound history. Protecting the revisions that runs used
  keeps every past image explainable and re-renderable (ADR 0002, ADR 0003 #2). Protecting head and
  published keeps editing and generation working.
- **Rejected:**
  - *Keeping everything and grouping drag rows in the History list* (recommended at first): no
    deletion code, but history grows without bound.
  - *Strictly 100 with only head and published protected:* old runs could point to deleted
    revisions.
  - *Squashing drag revisions on publish:* it rewrites history and makes undo after publish behave
    differently.
- This amends ADR 0002 #8 ("nothing is lost"). The rest of 0002 #8 stands.

## Consequences

- **Positive:**
  - One undo model (an immutable revision tree, a moving head, newest-child redo) now covers
    templates, brand copies and draft creatives, with the same keyboard shortcuts everywhere.
  - Brand copies get every template feature for free, drag included.
  - Every generated image traces to an exact template revision, brand revision and, from now on,
    creative revision.
  - The kept/undone rate gives the first measurable signal for the critique's value.
  - Template history stays bounded.
- **Negative:**
  - Task 1 grows. It needs two new tables, a draft lifecycle (open, generated, archived, copy), a
    "Continue" list, and server round-trips while typing (grouped).
  - Pruning adds deletion code to a model that never deleted before. It needs careful tests:
    re-pointing parents, protected revisions, and cost rows.
  - Undo in Template Builder reaches back only about 100 steps.
  - Three migrations touch existing tables: `templates` (3 columns), `runs` (1 column), and
    possibly the `template_revisions.source` values (see open points).
- **Deferred:**
  - Pruning for draft creatives and brands.
  - One-off per-creative layout tweaks (parked in the brainstorm). Drafts could later hold a
    settings override.
  - Pulling base-template changes into brand copies (parked).
  - Applying layout suggestions from the critique (parked).

## Open points to settle during build
- **Source values:** if `template_revisions.source` has a `CHECK` constraint, adding `drag` needs a
  table rebuild in the migration. Otherwise it's a code-only change.
- **When pruning runs:** inside the same transaction as `add_revision` (simplest), or as a
  background sweep.
- **Draft and template republishing:** when a template is republished while a draft is open,
  generation uses the template's current published revision and records it on the run. The draft's
  values are revalidated against the new manifest, and missing or extra fields are shown to the
  owner.
- **Draft list:** how many open drafts the "Continue" list shows, and whether old open drafts are
  archived automatically. Nothing is deleted.
- **AI review cost:** `ai_calls` needs a `creative_id` (nullable) so that review costs attach to
  the draft (task 1's ADR).
- **Frontend:** whether the Generate page moves to Preact + htm, like the builder, to hold the
  draft state, undo and redo, and the critique panel (task 1's ADR).
- **Tests:** existing tests for `storage/templates.py` undo should keep passing unchanged. Any
  change to them needs the owner's approval (CLAUDE.md).
