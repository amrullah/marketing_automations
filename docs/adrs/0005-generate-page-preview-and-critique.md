# ADR 0005: Generate Page — Live Preview, Instant Checks and AI Critique

- Status: Accepted
- Date: 2026-12-17
- Related spec: [generate-page-preview-and-critique](../specs/generate-page-preview-and-critique.md)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#7 preview, #9 AI, #10 costs,
  #11 frontend), [ADR 0004](0004-undo-and-edit-history.md) (#2 redo, #4 drafts, #5 draft
  revisions, #6 kept/undone recording)

## Context
The Generate page is filled in blind. The spec adds:
- a live preview;
- free instant checks against global limits;
- an on-demand AI critique with a fixed rubric, whose copy suggestions can be applied and undone;
- saved drafts with undo and redo.

ADR 0004 already settles the draft model (`creatives`, `creative_revisions`, closed on generate,
**Edit a copy**), newest-child redo, and the `critique_suggestions` table. This ADR settles how the
rest is built and answers the spec's open questions for architecture.

What exists today (from the code):
- **Generate page:** `static/index.html` + `static/app.js`, about 6 KB of vanilla JS. It posts
  1–3 **variations, each with its own copy**, to `POST /api/runs`.
- **Builder preview:** `builder/compiler.py:compile_document` compiles a revision with values,
  brand and product image. With `asset_mode="data"` fonts and images are inlined. The builder shows
  the result in a sandboxed `<iframe srcdoc>` (`static/builder/preview.js` `Frame`), debounced
  about 150 ms.
- **Generation:** `engine/service.py:create_run` compiles the **published** revision with the same
  function in `asset_mode="file"`, and Playwright renders it (`engine/renderer.py`). `fit.js` reports
  per-slot fit.
- **AI:** `ai/priced.py:PricedAI` (price check, validation, `ai_calls` logging). Template
  "Suggest improvements" already sends a Playwright PNG (`render_head_png` + `ai/images.py:shrink`).
- **Settings:** there is no owner-editable app setting. Only `prices.toml` exists.
- **Migrations:** numbered SQL files in `storage/migrations/`, currently `0001` to `0003`.

### Product decisions settled while drafting this ADR
These change the spec, which has been updated to match.
- **One creative per draft.** A draft holds one set of field values. Generating a draft produces
  **one image**, not 2–3 variations. For alternatives, the owner uses **Edit a copy** or starts
  another draft. `POST /api/runs` accepts exactly one variation (decision 9).
- **"Identical" means identical in Chromium browsers.** The preview and the output compile the
  same document. In Chrome or Edge the preview matches the generated image. In other browsers a
  small note says line breaks may differ.
- **Instant-check limits count words.** Defaults: hook ≤ 7 words, CTA ≤ 3 words, total text
  ≤ 20 words.
- **The Continue list shows the 10 most recently edited open drafts.** Archiving is manual only.

## Decisions

### 1. Preview: iframe of the published revision, compiled by the server
- **New endpoint:** `POST /api/creatives/{id}/preview`, body `{values, product_image_uri}`.
  - It compiles the template's **published** revision with the draft's brand and the given values,
    using `compile_document` in `asset_mode="data"`.
  - The page shows the result in the builder's `Frame` component (sandboxed `iframe srcdoc`).
  - Requests are debounced about 150 ms.
  - The preview takes unsaved values, so it does not wait for the 1 s typing save (ADR 0004 #5).
- Overflow is visible because the iframe runs `fit.js` in the owner's browser.
- **The match comes from construction.** The preview and generate call one shared helper that
  builds the same `CompileInput` from (published revision, brand, values, product image). The two
  paths differ only in asset mode.
- If the page is not running in a Chromium browser, it shows a small note: "Preview may differ
  slightly from the generated image outside Chrome/Edge."
- **Why:** this reuses the builder's proven preview path with no new rendering code, and it updates
  almost instantly. The owner chose it over an authoritative server render.
- **Rejected:**
  - *Iframe plus a Playwright render about 1 s after typing stops:* it guarantees an exact match in
    every browser and gives the authoritative overflow, but it adds a Chromium launch per idle save
    and more code.
  - *Server PNG only:* the match is exact, but each update takes 1–3 s unless a long-lived browser
    is added.
- **Accepted risk:** in Safari or Firefox the preview can wrap or shrink text slightly differently
  from the generated image. The Chromium note makes this visible.

### 2. Instant checks: in the browser, counted in words
- **Where:** a pure JS function on the Generate page. It runs on every change, so it is free and
  instant. It never blocks generation.
- **What it checks:**
  - **Hook:** the `headline` field, ≤ 7 words.
  - **CTA:** the `cta` field, ≤ 3 words.
  - **Total text:** all text fields of the template that are shown on the image, summed, ≤ 20
    words. This excludes `rating` and `image` fields.
  - A check is skipped when the template lacks that field.
- **Counting:** words are runs of non-whitespace characters.
- **Message:** the warning names the field, the limit and the excess, e.g. "Hook: 10 words, limit 7
  (+3)". It appears next to the field. The total-text warning appears above the fields.
- Character limits stay as they are: each template's `max_chars` (ADR 0002 #6) prevents overflow.
  The word limits judge excess.
- **Why:** checks in the browser cost nothing and need no round-trip. Words match how ad-text
  guidance is usually expressed, and they don't duplicate `max_chars`.
- **Rejected:**
  - *Character limits (40 / 20 / 125):* they overlap with `max_chars` and say less about crowding.
  - *Both words and characters:* twice as many numbers to tune, for little gain.

### 3. Global limits: an `app_settings` table and a settings screen
- **New table `app_settings`:** `key TEXT PRIMARY KEY`, `value_json`, `updated_at`.
- The limits live under the key `instant_checks`:
  `{"hook_max_words": 7, "cta_max_words": 3, "total_max_words": 20}`.
- Defaults are defined in code and used until the owner saves.
- **API:**
  - `GET /api/settings/instant-checks` returns the current limits, defaults applied.
  - `PUT /api/settings/instant-checks` validates (integers 1–200) and stores them.
- **Settings screen:** a small Preact page at `/settings`, linked from the Generate page.
  - The Generate page loads the limits once when it opens.
  - Changes apply to every brand and template the next time the page loads.
- **Why:** the owner edits these numbers in the UI, so they belong with the other data the UI
  edits. The table also gives later global settings a home.
- **Rejected:** *a git-tracked `checks.toml` like `prices.toml`:* a UI writing to a tracked file
  leaves the working tree dirty.

### 4. AI review: a Playwright PNG plus field values, on Opus
- **Endpoint:** `POST /api/creatives/{id}/review`.
  - The page first saves any pending typing, so the review always covers the saved head revision.
  - The server renders the head revision in Playwright, using the same compile helper (decision 1)
    in file mode.
  - It shrinks the image to a 1024 px long edge (`ai/images.py:shrink`, about 1.5k input tokens).
- **Input to the model:**
  - the image;
  - JSON with each text field's key, label, value and `max_chars`;
  - the brand name and the template style;
  - the rubric instructions (the system prompt).
  - No template HTML or CSS is sent.
- **Model:** `claude-opus-5-5` at **medium** effort, configured like the other features in
  `ai/config.py`: a new feature key, with an environment override for the effort level, and the
  usual fallback model.
- **Cost:** a review is expected to cost about $0.10–0.15. At 20–40 reviews a week that is
  roughly $2–6 a week. The real figure is confirmed from `ai_calls` during the build.
- **Synchronous,** like builder rounds: the endpoint runs in FastAPI's thread pool and the UI shows
  a spinner.
- **Why:** the spec needs the review to judge text over the photo, contrast, crowding and
  overflow, which needs the rendered image. Leaving the HTML out keeps tokens low. Opus is better
  at visual and tone judgements such as "too pushy?". At this volume the cost difference from
  Sonnet is small.
- **Rejected:**
  - *PNG + values + HTML/CSS:* several thousand more tokens, mainly to explain layout causes, and
    layout changes can only be advice on this page.
  - *Values + HTML only:* the model cannot see contrast or crowding.
  - *Sonnet:* cheaper, but weaker on visual judgement. It stays one configuration change away.

### 5. Rubric result: fixed items, suggestions tied to fields, stored per review
- **Structured output schema** (`output_config.format`):
  ```json
  {"items": [{"key": "hook|cta|visual_style|text_amount|pushiness",
              "verdict": "fine|needs_work",
              "why": "1–2 sentences",
              "suggestions": [{"field": "<field key>", "suggested": "<text>"}]}]}
  ```
- **Server validation** (with one automatic retry that feeds the problems back, as
  `BuilderService._round` does):
  - exactly five items, one per key;
  - every suggestion's `field` is a text field shown in the template;
  - `suggested` is within that field's `max_chars` and differs from the current value.
- If the retry also fails, the call is logged as `invalid_output`, the owner sees an error, and the
  draft is unchanged.
- **The server fills in `current`** from the revision that was reviewed. The model never quotes the
  current text, so a misquote cannot be applied.
- **Each suggestion gets a stable id** (`<item key>.<index>`, e.g. `hook.0`).
- **New table `creative_reviews`:**
  - `id`, `creative_id`, `creative_revision_id` (the revision reviewed)
  - `ai_call_id`
  - `status`: `ok | failed`
  - `result_json`: the validated items, with `current` filled in
  - `created_at`

  Reviews survive a reload. `GET /api/creatives/{id}` returns the latest review.
- **Why:** each suggestion maps to one field and can be applied without interpretation. The fixed
  items keep the critique specific. Storing the review lets the page reload without paying again,
  and gives decision 6 and ADR 0004 #6 the before and suggested texts.
- **Rejected:** *keeping reviews only in the browser:* a reload would lose a paid review.

### 6. Applying suggestions: one revision per apply, stale suggestions blocked
- **Endpoint:** `POST /api/creatives/{id}/apply`, body `{review_id, suggestion_ids[]}`.
  - It applies one or several suggestions as **one** revision with source `apply` (ADR 0004 #5), so
    one undo reverses them all.
  - The revision's `note` records the review id and the suggestion ids. ADR 0004 #6 uses it at
    generate.
- **Stale check:** a suggestion is stale when the field's value in the current head differs from
  its value in the reviewed revision.
  - Stale suggestions are shown greyed out ("text changed since review") and cannot be applied.
  - The server rejects them too, in case the page is out of date.
  - Other suggestions in the same review still apply.
- Undo and redo follow ADR 0004 #2. After an undo, a suggestion whose field is back at its reviewed
  value can be applied again.
- **Why:** this protects the owner's newer text without throwing away the rest of a paid review.
- **Rejected:**
  - *Apply anyway, overwriting:* it silently replaces newer text, recoverable only through undo.
  - *Any edit makes the whole review stale:* the owner pays again for unrelated edits.

### 7. Drafts on the page: lifecycle details
These settle ADR 0004's open points for task 1.
- **Endpoints** (all under `/api/creatives`):
  - `POST /api/creatives` creates a draft on the first edit after brand and template are chosen.
  - `GET /api/creatives?status=open&limit=10` feeds the Continue list.
  - `GET /api/creatives/{id}` returns the head, the mismatch report and the latest review.
  - `POST /api/creatives/{id}/revisions` saves typing (source `edit`, per field, on blur or after
    1 s idle).
  - `/undo`, `/redo`, `/archive`, `/unarchive`, `/copy` (**Edit a copy**), `/generate`, `/review`,
    `/apply` and `/preview`.
- **Continue list:** the 10 open drafts edited most recently, showing brand, template and last
  edited. Each has an **Archive** button. A "Show archived" view lets the owner reopen an archived
  draft. There is no automatic archiving, and nothing is deleted.
- **Product image:** uploaded when chosen, stored content-addressed under media as brand files are
  (ADR 0003 #1), and saved in a revision as `product_image_uri`. Changing the image is one `edit`
  revision.
- **Template republished during a draft:**
  - The preview and generate always use the template's current published revision.
  - On load and after each save, the server checks the head's values against the published
    manifest and returns a mismatch report:
    - removed fields: the value is kept in the revision but not rendered;
    - new required fields that are empty;
    - text that is now over a lower `max_chars`.
  - A banner lists them. Nothing is dropped silently.
  - Generate is blocked only by what already blocks it today: missing required fields, or text
    over `max_chars` (`validate_values`).
- **Generate:** `POST /api/creatives/{id}/generate`
  - creates a run with one variation from the head revision;
  - sets `runs.creative_revision_id`;
  - writes the `critique_suggestions` rows (ADR 0004 #6);
  - marks the draft `generated` (read-only).
- **Why:** the Continue list stays short at 10 without changing anything behind the owner's back.
  Following the published template keeps the rule that generation always uses the published
  revision.
- **Rejected:**
  - *Automatic archiving after 30 days* (recommended at first): the owner preferred manual control.
  - *Pinning a draft to the template revision it started on:* it would generate from a revision
    that is no longer published.

### 8. Cost attribution
- **`ai_calls` gains two nullable columns:** `creative_id` and `creative_revision_id`.
- **New feature value:** `creative_critique` is added to `FEATURES` in `costs/calls.py`. There is
  no CHECK constraint, so this is a code-only change.
- **On the page:** each review shows its cost, and the critique panel shows a running total for
  the draft. Creative reviews also appear in the existing cost history.
- **Why:** this is consistent with the builder's per-round cost and per-template total. It answers
  "what did polishing this creative cost?".
- **Rejected:** *showing per-review cost only:* there is no sense of the total spent on a creative.

### 9. Runs API: exactly one variation
- `POST /api/runs` now requires exactly one variation (HTTP 422 otherwise). The Generate page uses
  `POST /api/creatives/{id}/generate`.
- Old runs with several variations stay readable in History, unchanged.
- **Existing tests that send several variations will change.** The owner approved this on one
  condition: during the build, the affected tests and the exact edits are listed and confirmed
  before any change (CLAUDE.md).
- **Why:** one creative per draft is now the model, and the API should not offer a second one.
- **Rejected:** *keeping 1–3 on the old endpoint:* no test changes, but two generate models live on.

### 10. Frontend: the Generate page moves to Preact + htm
- `static/index.html` and `app.js` are rewritten as a Preact + htm page with vendored modules and
  no build step (ADR 0002 #11).
- **Components:** brand and template pickers, Continue list, fields with inline warnings, preview,
  critique panel, undo and redo, mismatch banner.
- The builder's `Frame` moves to a shared module (e.g. `static/common/preview.js`), used by both
  pages.
- Keyboard shortcuts follow ADR 0004 #2.
- The settings screen (decision 3) is a separate small Preact page.
- **Why:** the page now holds shared state (draft head, preview, warnings, review, undo and redo),
  the case in which ADR 0002 #11 chose Preact. The current JS is small, so the rewrite is cheap,
  and the whole UI ends up on one approach.
- **Rejected:** *extending the vanilla JS:* state syncing gets messy, and the preview component
  can't be shared.

### 11. Testing
- **Unit and API tests (default suite, no real AI):**
  - draft lifecycle: create on first edit, typing revisions, undo and redo across a reload,
    generated drafts are read-only, Edit a copy, archive and unarchive, Continue list ordering and
    limit;
  - review with `FakeBackend`: validation and retry, `current` filled by the server, storage,
    failure leaves the draft unchanged, cost row with `creative_id`;
  - apply: several suggestions as one revision, one undo reverts all, stale suggestions rejected;
  - recording at generate: kept, undone, edited after apply;
  - mismatch report after a template is republished;
  - settings API: defaults, validation, persistence;
  - instant-check word counting: tested as a pure JS function if a JS runner is available,
    otherwise covered by the Playwright test below.
- **Compile parity:** the preview and generate build the same `CompileInput` from one draft
  revision, and their documents differ only in asset URLs.
- **Playwright pixel comparison:** render the preview HTML (data mode) in Playwright, generate the
  same draft, and compare the two PNGs. The tolerance is near zero (see open points).
- **One end-to-end test:** create a draft, apply a faked review, generate, check the run and the
  `critique_suggestions` rows.
- **Real AI:** one optional `live` smoke test of the review. It never runs without the owner's
  permission (CLAUDE.md).
- Existing tests for `storage/templates.py` and the builder keep passing unchanged. Run tests that
  change because of decision 9 are listed for the owner first.
- **Rejected:** *compile parity alone, without pixel comparison:* it is faster, but it would not
  catch differences between data mode and file mode asset loading (fonts, images).

## Consequences

- **Positive:**
  - The owner sees the creative while typing, and in Chrome or Edge the preview matches the result.
  - Weak hooks, long CTAs and too much text are flagged for free. An on-demand critique covers what
    rules cannot: contrast over the photo, crowding, tone.
  - Suggestions apply mechanically, with undo, and the kept/undone rate measures the critique's
    worth.
  - The Generate page joins the builder and Brand Kits on Preact + htm, and shares the preview
    component with the builder.
  - Every generated image traces to a draft revision, and every review's cost to a draft.
- **Negative:**
  - Task 1 is large:
    - one migration with `creatives`, `creative_revisions`, `creative_reviews`,
      `critique_suggestions`, `app_settings`, plus new columns on `runs` and `ai_calls`;
    - about 12 new endpoints;
    - a frontend rewrite;
    - a settings page.
  - Generating several copy variations at once is gone. Alternatives now take separate drafts.
  - Existing run tests change (with prior approval).
  - Outside Chromium the preview is not exact.
  - Each review starts its own Chromium (seconds) on top of the AI call (10–60 s).
  - The pixel-comparison test adds Chromium time to the default suite.
- **Deferred:**
  - Applying layout suggestions from the critique (parked in the spec).
  - Showing the kept/undone rate to the owner.
  - Instant-check limits per brand.
  - A long-lived Playwright browser, if review or test latency becomes a problem.
  - Automatic archiving of old drafts.
  - Pruning draft revisions (ADR 0004).

## Open points to settle during build
- **Preview payload:** `asset_mode="data"` inlines fonts and the product image on every debounced
  request. That should be fine on localhost. If it feels slow, add a URL asset mode served by the
  media routes. Fonts in an iframe sandboxed without `allow-same-origin` then need CORS headers.
- **Pixel tolerance:** start with exact equality. If anti-aliasing differs between data mode and
  file mode, allow a very small differing-pixel ratio and record the value in the test.
- **Rubric prompt:** wording per item, especially "too pushy?" and "text amount" relative to the
  word limits. Tune it against a few real creatives with the owner, using live calls only with
  permission.
- **Prompt caching:** the rubric system prompt may fall below the model's minimum cacheable
  length. If so, skip caching.
- **Migration number:** the next free number in `storage/migrations/` (expected `0004`). ADR 0004's
  `templates` columns for brand copies belong to task 4, not this migration.
- **Run tests to change** for decision 9: list them with the exact edits and get the owner's
  confirmation before changing them.

## Notes from the build
Deviations from the decisions above, found while implementing.
- **Preview before a draft exists (decision 1):** the spec shows the preview as soon as a brand and a template
  are chosen, but `POST /api/creatives/{id}/preview` needs a draft. We added `POST /api/creatives/preview`
  (body: brand, template, values, product image). Both endpoints call one service method, so they compile the
  same document. The Generate page uses the draft-less one.
- **"Differ only in asset URLs" (decision 1 and 11):** not exactly. In data mode the compiler also appends a
  one-line script, `document.fonts.ready.then(function(){window.fitText();});`, because the browser has no
  Playwright to call `fitText()`. The Renderer makes the same call in file mode. The parity test ignores that
  line. The Playwright pixel comparison of the preview and the generated image is exact (zero differing pixels),
  so the tolerance in the open points stays at none.
- **Product image upload (decision 7):** added `POST /api/creatives/{id}/product-image`, which stores the file
  content-addressed under `media/creatives/` and records it as one `edit` revision.
- **Resuming after a reload:** the page keeps the open draft's id in the URL hash (`#draft=<id>`), so a reload
  returns to it, and undo and redo still work. The Continue list opens any other draft.
- **Existing test changed:** `test_e2e_render.py::test_api_generates_validated_variations` now sends one
  variation (decision 9, approved).

