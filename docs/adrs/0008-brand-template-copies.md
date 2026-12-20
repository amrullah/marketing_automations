# ADR 0008: Brand-Specific Template Copies — Links, Notes and Lists

- Status: Accepted
- Date: 2026-12-20
- Related spec: [brand-template-copies](../specs/brand-template-copies.md)
- Builds on: [ADR 0004](0004-undo-and-edit-history.md) (#3 brand copies are template rows, #7 pruning),
  [ADR 0002](0002-template-builder-architecture.md) (#8 storage, duplicate, export/import),
  [ADR 0003](0003-brand-kit-extraction-architecture.md) (#2 brand retire),
  [ADR 0005](0005-generate-page-preview-and-critique.md) (Generate page),
  [ADR 0007](0007-reference-library.md) (#3 reference link rules)

## Context

The spec asks for a full, independent template that belongs to one brand and is made from a base
template. It is listed first on Generate for that brand, and it shows a note when its base has changed.
[ADR 0004 #3](0004-undo-and-edit-history.md) already settled the core model, and this ADR builds on it
without reopening it:

- A copy is a row in `templates` with `brand_id`, `base_template_id` and `base_revision_id`. A base
  template has `brand_id = NULL`.
- A copy has its own revision tree, so undo, redo, History, publish, stress test, export, cost
  tracking and drag all work on it without new code.
- The "base changed" note compares ids only, and `base_revision_id` is not protected from pruning.
- A copy starts as a draft and must be saved before it appears on Generate.

What the code looks like today:

- None of those columns exist. The last migration is `0006_reference_library.sql`, so this is
  migration `0007`.
- `TemplateRepository.duplicate` copies the **head** revision and carries `reference_id` and the two
  reference URIs. It is reached through `POST /api/builder/templates` with `from_template_id`.
- `template_revisions.source` has no `CHECK` constraint since migration `0005`. Allowed values are
  checked in code (`SOURCES` in `storage/templates.py`).
- `GET /api/templates` (Generate) takes no brand filter. The Generate page loads brands and templates
  once, in parallel, and shows two plain `<select>` elements.
- Template export writes `meta.json` (`format`, `name`, `style`) plus the head revision. Import always
  creates a draft base template.
- Nothing cascades from brand retire to templates. Brand retire only hides the brand from the pickers.

Volume is small (two clients, one tweak a week). The decisions below favour the least new code and
nothing that can drift.

### Product decisions settled while drafting this ADR

These two go beyond the spec as first written. The spec has been updated to match.

- **Copies travel in template zips** (decision 7), carrying their brand and base. The spec was silent.
- **Copies count in a reference's "made from this reference" list** (decision 8), like duplicates do.

## Decisions

### 1. Schema: four nullable columns on `templates`

We decided to add migration `0007_brand_copies.sql`:

- `templates.brand_id`: nullable, references `brands(id)`. `NULL` means a base template.
- `templates.base_template_id`: nullable, references `templates(id)`.
- `templates.base_revision_id`: nullable, no foreign key. The base's published revision the copy was
  made from.
- `templates.base_seen_revision_id`: nullable, no foreign key. The base's published revision the owner
  last saw. Equal to `base_revision_id` when the copy is made, and moved by "dismiss" (decision 4).
- Indexes on `brand_id` and `base_template_id`.

The two revision ids have no foreign key because pruning may delete those revisions
([ADR 0004 #7](0004-undo-and-edit-history.md)). The note compares ids only.

Rules, enforced in `TemplateRepository` and returned as 409 by the API:

- The base must be a base template (`brand_id IS NULL`), have a published revision, and not be
  retired. A copy cannot be copied again.
- The brand must exist and be active.
- Several copies of one base for one brand are allowed. Names are not unique.
- **Duplicate of a copy is rejected.** The owner uses Promote (decision 6) instead. Duplicate of a base
  is unchanged and creates a base.
- A run or creative for a copy must use the copy's own brand. Creating a run or creative whose
  `brand_id` differs from the template's `brand_id` (when set) is rejected with 409. Base templates
  have no such check.

- **Why:** this is the model ADR 0004 chose. The two ids give "made from" and "seen" separately, so
  dismissing a note never erases where a copy came from.
- **Rejected:**
  - *Overwriting `base_revision_id` on dismiss* (no extra column, but the origin version is lost).
  - *A dismissals table of (copy, base revision, time)* (history nobody asked to review, and joins).

### 2. Making a copy: from the base's published revision, as a draft

- A new `TemplateRepository.make_copy(base_id, brand_id, name)` creates a template with the base's
  **published** revision as its first revision (html, css, settings, manifest), the base's `style`,
  and the base's `reference_id` and reference URIs. It sets all four columns, with
  `base_seen_revision_id = base_revision_id`.
- The first revision has the new source `copy` and a note "Copy of <base name> for <brand name>".
  `copy` is added to `SOURCES` (code only, as in migration `0005`).
- The copy is a **draft**. It appears on Generate after its first Save (the existing stress test and
  `publish`), as ADR 0004 #3 says. It opens in the Template Builder editor straight away.
- A default name "<base name> – <brand name>" is offered by the UI. The API requires a non-empty name.
- API: `POST /api/builder/templates/{tid}/copy` with `brand_id` and `name`, returning the new template.

- **Why:** the published revision is what Generate uses, so it is what the client's work is based on,
  and it is what `base_revision_id` names. Unsaved base edits never leak into a copy. A draft copy
  that is abandoned never clutters a brand's Generate list.
- **Rejected:**
  - *Copying the head revision like Duplicate* (it may carry unsaved base edits, and
    `base_revision_id` would not match the content).
  - *Publishing the copy immediately* (usable at once, but abandoned identical copies would pile up
    in the brand's list).
- **Trade-off:** `make_copy` is a second method next to `duplicate`, with a small amount of shared
  code. It is not a flag on `duplicate`, because the two differ in source revision, links and rules.

### 3. The notes are derived in the list query, not stored

- **"Base changed"** is true when the base's `published_revision_id` ≠ the copy's
  `base_seen_revision_id`. **"Base retired"** is true when the base's `status = 'retired'`.
- Both are computed by a self-join of `templates` in the list queries and returned as `base_changed`
  and `base_retired`. Nothing is written when a base is saved, so there is nothing to keep in sync.
- When the base is retired the UI shows "base retired" and hides the change note, as the spec allows.
  The API still returns both flags.
- Rename of the base needs no work: the link is an id, and `base_name` is read live.
- Retiring a brand needs no work on templates: the brand disappears from the pickers, and the Generate
  list for a retired brand returns base templates only (decision 5). Restoring the brand shows the
  copies again.

- **Why:** at two clients the join costs nothing, and a derived value cannot drift from the truth.
- **Rejected:** *a stored flag on each copy, set whenever a base is saved* (slightly faster reads, but
  extra writes inside `publish` and a flag that can drift).

### 4. Dismissing the note: a plain update, not a revision

- `POST /api/builder/templates/{tid}/dismiss-base-note` sets `base_seen_revision_id` to the base's
  current `published_revision_id`. It returns 409 for a template that is not a copy.
- It creates **no revision** and does not change `updated_at`, so the list order does not jump. It is
  not part of undo. The note returns by itself when the base is published again.

- **Why:** dismissing is not a change to the template's content. A revision would pollute History and
  could be undone into a confusing state.
- **Rejected:** *recording the dismissal as a template revision* (noise in History and the 100-revision
  cap).

### 5. Lists: server-side brand filter on Generate, a separate section in the builder

**Generate**
- `GET /api/templates?brand_id=<id>` returns the brand's active copies (with a published revision)
  first, newest first, then all base templates. Without `brand_id` it returns base templates only, as
  today. An unknown brand returns 404. A retired brand returns base templates only.
- `TemplateOut` gains `kind` (`base | copy`), `brand_id`, `brand_name`, `base_name`, `base_changed` and
  `base_retired`. For base templates the new fields are `null`/`false`.
- The page refetches the template list when the brand changes (it keeps both selects, with an
  `<optgroup>` for "<brand> copies" above "Base templates"). Copies show a "Copy" marker and the notes.
  A "Dismiss" action sits next to the note.
- Other brands' copies never reach the browser.

**Template Builder**
- `GET /api/builder/templates` returns every template with the same new fields.
- The list shows base templates first, then a "Brand copies" section grouped by brand, with each
  row showing its base and the notes. Copies of retired brands are listed under that brand, dimmed.
- "Make a copy for a brand…" is an action on base rows and in the editor header. It asks for the
  brand (a picker of active brands) and the name. Duplicate is not shown on copies; Promote is
  (decision 6).
- On Generate the same action appears when a brand and a base template are selected. It calls the same
  endpoint with the brand pre-filled and opens the editor.

**Preview, checks, critique, generation**
- No change. A copy is a template, so `template_id` on runs, creatives, and `ai_calls` already points
  at it. No new column is needed on `runs`. The brand check in decision 1 is the only guard.

- **Why:** the server knows the rules, the payload does not grow with every client, and the Builder
  list stays readable as copies multiply.
- **Rejected:**
  - *Returning all copies and filtering in the browser* (the payload grows with each client, and the
    rule "only this brand's copies" would live in JavaScript).
  - *A flat Builder list with a "Copy · <brand>" badge* (the smallest change, but noisy as clients are
    added).

### 6. Promote: a new, unlinked draft base

- `POST /api/builder/templates/{tid}/promote` with `name` creates a new base template (`brand_id`
  `NULL`) from the copy's **published** revision, as a draft until its first Save. The first
  revision has the source `promote` and the note "Promoted from <copy name> (<brand name>)". The new
  template inherits the copy's reference link. The copy is untouched.
- There is no stored link back to the copy. The origin lives only in the first revision's note.

- **Why:** it is the same shape as `make_copy` with the links cleared, and nothing in the spec needs a
  live link. A base never depends on a client's copy.
- **Rejected:** *a `promoted_from_id` column* (it adds a column and a dangling-link case, and nothing
  uses it).

### 7. Export and import: copies carry their brand and base

We decided that a template zip for a copy carries its links.

- `meta.json` gains optional `brand_id`, `base_template_id` and `base_name`. The `format` value
  stays, because old zips simply lack these fields and old readers ignore them.
- Import creates a copy only when the brand exists and the base template exists, is a base template,
  and has a published revision. Otherwise it imports a normal base template and returns a message
  such as "Brand not found, imported as a base template".
- An imported copy sets `base_revision_id` and `base_seen_revision_id` to the base's **current**
  published revision, because the zip's revision ids mean nothing here. It starts as a draft.
- Brand zips ([ADR 0003 #9](0003-brand-kit-extraction-architecture.md)) are unchanged and do not
  include copies.

- **Why:** the owner chose this, so a backup or a restore of a template keeps its client link.
- **Rejected:** *exporting a copy as a plain template and always importing a base* (no format change,
  but a restored copy loses its brand).
- **Accepted risk:** a copy imported after its base changed shows no "base changed" note, because the
  zip cannot say which base version the copy was made from. Moving a copy to another installation
  works only when the brand and base ids match.

### 8. References: copies inherit the link and count

- A copy inherits `reference_id` and the two reference URIs from its base, as duplicates do
  ([ADR 0007 #3](0007-reference-library.md)). Promote inherits them from the copy.
- The "made from this reference" list and count use the existing query, so **copies are included**
  like duplicates.

- **Why:** the owner chose consistency with duplicates, so the list says what really came from the
  reference and no query changes.
- **Rejected:** *hiding copies from the reference's list* (a client tweak would not inflate the count,
  but it adds a query condition and a second rule to explain).
- **Trade-off:** each client tweak adds a row to the reference's list. The row should carry a "Copy"
  marker (see open points).

### 9. Testing

- **Repo tests:** `make_copy` (source revision, the four columns, rules in decision 1), promote,
  dismiss, derived `base_changed` and `base_retired` after a base publish and a base retire, brand
  filter in the list, brand retire hiding copies from Generate.
- **API tests:** the new endpoints and their 409 and 404 cases, `GET /api/templates` with and
  without `brand_id`, the run and creative brand check, export and import round trip including the
  fallback to a base template.
- **Migration test:** `0007` applies on a database with existing templates, which all remain base
  templates.
- **No AI calls.** Copying, promoting and dismissing make none. Tests for them use the existing fake
  AI client and never `-m live`.
- **Existing tests** (`test_templates_repo.py`, `test_builder_api.py`, `test_references_api.py`) are
  expected to pass unchanged. The new response fields are additive. Any change to them needs the
  owner's approval (CLAUDE.md).

## Consequences

- **Positive:**
  - A client tweak no longer touches the shared template, and a copy gets every template feature
    (drag, undo, History, export, cost tracking) with no new code.
  - Notes are derived, so they cannot drift. Dismissing never loses a copy's origin.
  - Existing templates, runs and tests need no migration beyond four nullable columns.
  - Runs need no new column. The template id already identifies the copy.
- **Negative:**
  - `templates` grows from 11 to 15 columns, and the list queries gain a self-join.
  - `make_copy` and `promote` are close to `duplicate`. Three similar methods need to be kept
    consistent (for example when a new column is added to `templates`).
  - A copy imported late shows no "base changed" note (decision 7).
  - Each copy of a base inflates its reference's "made from" list (decision 8).
  - The Generate page's template list now depends on the selected brand, so the page makes another
    request when the brand changes.
- **Deferred:**
  - Pulling or merging base changes into a copy, and a side-by-side comparison (parked).
  - Copies in brand zips.
  - Making the "dismiss" action undoable.
  - Deleting copies, and copying a copy.
  - One-off per-creative tweaks and per-brand limits for instant checks (parked in the brainstorm).

## Open points to settle during build

- **History labels:** the new sources `copy` and `promote` need labels in the History list.
- **Reference list marker:** how the "made from this reference" rows mark copies (decision 8).
- **Selected template on brand change:** when the brand changes on Generate and the chosen copy is no
  longer in the list, the page clears the template (as it clears values on a template change today).
  Confirm this feels right in use.
- **Copy of an unfinished base:** the UI hides "Make a copy" on drafts and retired bases. Confirm the
  message for the 409.

## Build notes (2026-12-20)

- **History labels:** done. `copy` is "Made as a brand copy" and `promote` is "Promoted from a copy".
- **Reference list marker:** done. Rows for copies show "(copy)", and `templates_made_from` returns an extra `brand_id`.
- **Selected template on brand change:** done as proposed. The page clears the template when it is no longer in
  the refetched list (not when a draft is open). Still to confirm in use.
- **Copy of an unfinished base:** the API returns 409 with a plain message. The UI shows "Make a copy" only on
  active templates.
- **Deviation:** `POST /api/builder/templates/{tid}/copy` returns a response that is the template state (as
  `GET /templates/{tid}`), so the editor can open it at once. Import returns the template plus an optional
  `message`. A wrong-brand run or creative returns 409 through a new `WrongBrand` error. `notes()` is the single
  self-join query for the derived fields.
- **Not covered:** the brand-kit preview picker (`/api/brands/meta` templates) still lists every active
  template, copies included. Brand retire does not hide a copy there.
