# ADR 0002: Architecture for the Template Builder (and contracts for Brand Kits)

- Status: Accepted
- Date: 2026-12-10
- Related spec: [template-builder-and-brand-kit.md](../specs/template-builder-and-brand-kit.md)
- Builds on: [ADR 0001](0001-creative-pattern-library-poc-architecture.md)
- Changed by: [complete-first-drafts](../improvements/2026-12-28-complete-first-drafts.md)

## Context

The PoC proved that a hand-written HTML/CSS template turns content into post-ready images,
deterministically. The spec now asks for templates to be created and tweaked **without code**, with
AI help, plus brand kits extracted from a client image (Phase 2).

This ADR decides Phase 1 (Template Builder + cost observability) in full. For Phase 2 it decides only
the **contracts** that Phase 1 templates depend on (colour roles, font roles, where brand kits live).
Colour extraction and the brand UI get their own ADR when Phase 2 starts.

One principle carries over from ADR 0001 and frames everything below: **AI is used only at design
time. Image generation stays deterministic and makes no AI calls.**

## Decisions

### 1. Template format: AI-written HTML + CSS under a contract that the tool enforces
A template is AI-authored markup and CSS, like the PoC template, but it has to obey a contract.
After every AI round, the tool parses the output and enforces the contract. The AI is never trusted
to follow it unchecked.

A template revision has four parts:

| Part | Written by | Contents |
|---|---|---|
| `html` | AI | Body markup only, inside a root `.canvas` (1080 × 1350) |
| `css` | AI | Styles for that markup |
| `settings` | Tool (controls), AI may propose changes | Values for the simple controls (decision 2) |
| `manifest` | Tool | Name, style, fields used, per-field max length, product-image mode |

Contract rules (checked by a validator; any violation fails the round):
- **Slots:** content goes only into elements marked `data-slot="<field>"`, where the field comes from
  the field catalog (decision 6). Text slots must be fixed-size boxes so shrink-to-fit works.
  The **tool** fills slots (text content, image `src`). AI output contains no Jinja, so template
  injection isn't possible.
- **Logo:** `data-slot="logo"` must be absolutely positioned, so the corner presets work.
- **Optional elements** carry `data-optional`, so the tool can hide them.
- **Colours** only as `var(--color-<role>)`, `transparent`, `currentColor`, `color-mix()` of role
  variables, or black/white with alpha (for shadows and overlays). No hex, rgb or named colours.
- **Fonts** only as `var(--font-<role>)`.
- **Forbidden:** `<script>`, `<link>`, `<iframe>`, `<object>`, `<embed>`, `<form>`, inline `style`
  and `on*` attributes, `@import`, `@font-face`, `url()`, `!important`.

Parsing uses `beautifulsoup4` (stdlib parser) for HTML and `tinycss2` for CSS.

**On a violation:** the validation errors go back to the AI for **one** automatic retry, which is
logged and costed like any other call. If the retry also fails, the round is rejected, the previous
revision stays current, and the user sees a plain-language message.

**Extra safety layer:** Playwright aborts every network request except the tool's own `file://`
assets and `data:` URIs. The builder preview runs in an `<iframe sandbox="allow-scripts">` (no
same-origin access).

- **Why:** This gives the most design freedom, so weekly templates don't all look alike. It keeps
  the PoC rendering path. Enforcing the contract in the tool turns "the AI forgot the contract" into
  a retry, not a broken template.
- **Rejected:** A structured JSON layout spec (reliable controls, but the AI could only produce what
  the schema expresses). A hybrid spec with a CSS escape hatch (two ways to say the same thing).
- **Accepted risk:** A design the AI can't express within the contract (e.g. decorative images) needs
  a contract change, i.e. code.

### 2. Simple controls: a settings layer owned by the tool and applied after the AI's CSS
The controls never call the AI. They edit `settings`, which the compiler turns into CSS. To make
sure the controls always win:
- The AI's CSS is wrapped in `@layer ai { … }`. The controls' CSS goes outside any layer, so it
  always overrides the AI's CSS, whatever the specificity. That's why `!important` is forbidden in
  AI CSS.
- **Per text slot:** font role, size range (max/min px, which feed `fit.js`), weight, alignment,
  letter-spacing, line-height, text case, max characters.
- **Product image:** position preset plus offset and size, applied as `transform: translate() scale()`.
  This works whatever layout the AI used.
- **Logo:** corner preset and height (absolute `top/left/right/bottom`).
- **Optional elements:** shown or hidden. A hidden field isn't asked for in the generate form.

The AI receives the current settings with each round. It may return a `settings_patch` (e.g. "make
the headline bigger"), so it doesn't overwrite control values by rewriting the CSS.

- **Why:** Common changes are instant, free and reliable, and they keep working even after the AI
  restructures the layout.
- **Rejected:** Controls that depend on CSS variables the AI must define (they break silently when
  the AI doesn't define them).

### 3. Typography: the template sets a default font, the brand may override it
- Text slots refer to a font **role** (`heading` or `body`). Each role has a default family in the
  template, picked from the curated list.
- A slot can be **locked**, e.g. a decorative display font that must not change per brand.
- Font used when generating an image: if the slot is locked, the template's font. Otherwise the
  brand's font for that role, if the brand has one. Otherwise the template's default.
- **Curated fonts:** 30–50 OFL-licensed families stored as `woff2` files in the repo, with a
  catalogue (family, category serif/sans/script/display, weights). Fonts load from local files,
  never from the network, so renders stay deterministic and work offline.
- The stress test (decision 7) runs with the template's default fonts. **If a brand font overflows
  at generation, that variation is marked failed** and the reason names the font, as in the PoC.
- **Accepted consequence:** a template that passed the stress test can still fail for a brand with a
  wide font. The Phase 2 "preview with a saved brand" is the planned fix for this.

### 4. Colour roles: 5 core roles plus derived roles (contract for Phase 2)
- **Core (stored per brand):** `primary`, `secondary`, `accent`, `background`, `text`. These match
  what Phase 2 extraction will produce.
- **Derived (calculated by the tool; a brand may override any of them):** `on_primary`,
  `on_secondary`, `on_accent` (whichever of `text`/`background`/black/white contrasts best),
  `surface` (`background` mixed slightly towards `text`), `muted_text` (`text` mixed towards
  `background`).
- In CSS they are exposed as `--color-<role>`. Templates may use only these roles.
- **Pinespin migration:** `brand.json` moves to the new schema. Its current `surface`, `muted_text`
  and `cta_text` values become overrides, so it looks the same as before.
- **5 preset palettes** (light, dark, saturated, pastel, monochrome) are defined in core roles only,
  so the derivation is exercised as well.
- **Contrast check (warning only):** in the browser, for every text slot, the tool compares the
  computed text colour with the first solid background behind it (WCAG ratio: 3:1 for text ≥ 24 px,
  else 4.5:1). Text over an image or gradient is reported as "can't check". Contrast results never
  block saving.
- **Why:** Templates built in Phase 1 bind to these role names, so they have to be fixed now.
  Derived "on-" colours give readable text on brand colours automatically.
- **Rejected:** The PoC's 7 roles (Phase 2 extraction would have to guess CTA colours). A larger
  role set (more for the user to set per brand).

### 5. Product image mode
Each template's product slot is marked `cutout` or `photo` in the manifest. Built-in samples include
both kinds. The preview uses the kind that matches, and the generate form tells the user which kind
of image the template expects.
- **Why:** Background removal is out of scope. Without this, templates designed around cut-outs
  would quietly look poor with real photos.

### 6. Field catalog and the generate form adapting to the template
- **Fixed catalog** (the AI can't invent fields): `headline`, `sub_headline`, `offer`, `promo_code`,
  `cta`, `testimonial`, `customer_name`, `star_rating` (1–5; the tool fills in star glyphs),
  `benefit_1`…`benefit_4`, `product_image`. Each entry has a type, a label, a default and maximum
  `max_chars`, and short/long sample texts per style.
- **Benefit points have a fixed count per template** (e.g. exactly 3), not 2–4 per run, so the stress
  test covers the one layout that will actually be used.
- The template manifest lists its fields, which are required, and the max length of each (within the
  catalog's limits).
- **Generate API:** the fixed `VariationIn` (headline/offer/cta) is replaced by validation against the
  chosen template's manifest. The product image stays shared per run and text fields vary per
  variation, as in the PoC.
- Each run records `template_id`, the **published revision id** and the brand. Variation values are
  stored as JSON instead of fixed columns.
- Run image references (`product_image`, variation `image`) become media-relative URIs like
  `runs/<run_id>/variation_1.png`, as described under "Media paths" in decision 8. The migration
  rewrites existing PoC rows from bare filenames.

### 7. Preview and stress test: live preview in the browser, authoritative checks in Playwright
- **Live preview:** the server compiles the revision (slots filled, brand/palette variables, fonts,
  `fit.js`, settings CSS) and the page shows it in sandboxed iframes. Control changes are debounced,
  about 150 ms. The palette grid is 5 iframes.
- **Authoritative checks run server-side in Playwright**, the same engine as generation. The user's
  browser (Firefox, Safari) may lay text out slightly differently, and the server's verdict wins.
- **Stress test:** text at short / long / max length (realistic sample text cut or padded to
  `max_chars`), using the template's default fonts and the matching product sample. It checks fit,
  images and fonts using the PoC validation, plus contrast across all 5 palettes. It returns a grid
  of screenshots.
- **Save rule:** a failed fit check stops the save, and the user can override it (`force: true` on
  the save request). Contrast only shows warnings.
- One Chromium per check request, as in ADR 0001. A long-lived browser is deferred until speed
  becomes a problem.

### 8. Storage: SQLite + `data/` for templates, with revisions and export
- **Tables:**
  - `templates`: id, name, style, status `draft | active | retired`, `head_revision_id`,
    `published_revision_id`, `reference_image_uri` and `reference_thumb_uri` (media-relative, see
    "Media paths" below, both nullable), timestamps.
  - `template_revisions`: id, template_id, parent_id, source
    `ai_create | ai_edit | ai_suggest | controls | import`, html, css, settings, manifest, note,
    created_at.
- **Undo/history:** undo moves `head_revision_id` back. Any new change creates a child revision of
  the head, so nothing is lost. Control changes are grouped into one revision per commit (slider
  release, or 1 s idle), not one per pixel.
  *Amended by [ADR 0004](0004-undo-and-edit-history.md): redo added, and history is capped at the
  latest 100 revisions plus protected ones.*
- **Draft vs published:** a template exists as a draft from its first AI round, so costs of
  abandoned sessions are attributed to it. **Save** = stress test on the head revision, then set
  `published_revision_id` and status `active`. Generation always uses the published revision, so a
  half-finished edit never reaches the generate form.
- **Duplicate** copies the head revision into a new template. **Rename** edits the name. **Retire**
  sets the status; nothing is deleted.
- **Files:** the reference image (the original plus the shrunk copy the AI saw) is stored under
  `templates/<id>/`, and user-uploaded sample images under `builder/`, both relative to the media
  root (see "Media paths").
- **Media paths (store relative, resolve at runtime):**
  - The database stores only **media-relative URIs**, e.g. `templates/<id>/reference.png`. It never
    stores absolute paths or `file://` URLs.
  - A single setting, `media_root`, lives in `settings.py` and is the base directory for all media
    (default: the existing data directory, e.g. `/Users/.../data/`; overridable through an
    environment variable so tests and deployments can point elsewhere).
  - The location actually used is computed on demand as `media_root + uri`. Two small helpers in
    `settings.py` do this: one gives the filesystem path (what Playwright and Pillow need, and the
    `file://` URL is derived from it), the other gives the URL the browser uses (e.g.
    `/media/templates/<id>/reference.png`, served by FastAPI from `media_root`).
  - **Safety:** a stored URI must be relative and must not contain `..`. The resolver rejects
    anything that would leave `media_root`, as the PoC brand loader already does.
  - **Applies to every stored file reference,** not only templates: the same rule covers run
    outputs and product images (`runs/<run_id>/variation_1.png`, replacing the PoC's bare filenames
    plus a runs folder) and, in Phase 2, brand logos and fonts (`brands/<id>/...`).
  - **Why:** moving `data/` to another machine or disk, restoring a backup, or later moving media to
    object storage (S3 or similar) means changing one setting, not rewriting database rows.
    Template ids stay the only identity; paths are never derived from stale absolute locations.
- **Export/import** of a template as a zip (manifest, html, css, settings, reference image). It
  doubles as a backup, because `data/` is git-ignored.
- **PoC template:** `minimal_product` is converted to the contract by hand and committed as a
  **seed** under `src/marketing_automations/seeds/`. It is imported on first start, then edited in
  the builder like any other template.
- **Schema migrations:** `PRAGMA user_version` plus ordered SQL scripts, still without an ORM. The
  `runs`/`variations` change in decision 6 needs this now. ADR 0001 deferred it.
- **Rejected:** published templates as git-tracked files (chosen against: one storage place is
  simpler). Revisions as numbered files (cost and history queries would mean scanning files).

### 9. AI integration: Claude through the Anthropic Python SDK
- **Models (configurable, never hard-coded in call sites):**
  - First draft and "Suggest improvements": `claude-opus-5-5`.
  - Chat edits and accepting a suggestion: `claude-sonnet-5-5`.
  - Effort level per feature is set explicitly in config and tuned during the build.
- **Rounds are stateless.** Each request contains:
  - the cached system prompt: contract, field catalog, style guidance, font list, colour roles;
  - the current revision (html, css, settings, manifest);
  - the shrunk reference image, if any;
  - the last few chat messages;
  - the new request.

  There is no long-running conversation, so switching models between rounds is harmless. Prompt
  caching applies to the system prompt (caches are per model).
- **Structured output** (`output_config.format`):
  - Create/edit returns `{html, css, settings_patch, fields, notes}`.
  - Suggest returns `{suggestions: [{title, why, change_request}]}`. Suggest gets a PNG of the current
    design (vision).
  - Accepting a suggestion sends its `change_request` as a normal edit round, on the cheaper model.
- **Streaming with `get_final_message()`** avoids HTTP timeouts on long outputs. The endpoint is
  synchronous (runs in FastAPI's thread pool) and the UI shows a spinner. Expect 10–60 s per round.
  No job queue (consistent with ADR 0001).
- **Server-side refusal fallback** is enabled. Cost logging prices each part of a call at the rate of
  the model that actually served it (decision 10).
- **Image intake:** JPEG/PNG/WEBP, ≤ 5 MB, verified with Pillow (reusing the PoC check). It is shrunk
  to a 1024 px long edge before any AI call, about 1.5k input tokens per image.
- **Rough cost:** about $0.20 per Opus round and $0.10 per Sonnet round before caching. About $2 for
  a typical 15-round template.

### 10. Cost observability: costs calculated from an owner-maintained price list
- **`prices.toml`** (git-tracked, so price changes show in history) lists, per model, explicit
  per-million-token prices for `input`, `output`, `cache_write_5m`, `cache_write_1h`, `cache_read`,
  each with an `effective_from` date. Explicit values are used, not multipliers, because models
  don't share one ratio.
- **No price entry, no call.** If a model has no price, the AI call is refused before it is sent, so
  no cost is ever missing.
- **`ai_calls` table:**
  - when it happened, feature (`template_create | template_edit | template_suggest |
    brand_font_suggest`), template/revision (or brand) id;
  - requested model and serving model(s);
  - token counts per category (thinking counts as output, images as input);
  - **a snapshot of the unit prices used**;
  - cost in integer micro-dollars;
  - status `ok | invalid_output | refused | error`, and the API request id.
- Calls that fail or are retried after a contract violation are logged too. They still cost money.
- **Builder:** cost per round, plus a running total for the template. **History view:** cost per
  template and per month (simple SQL over `ai_calls`).
- **Why:** The snapshot keeps old figures verifiable against the price list in force when the call
  was made, even after a price change. Micro-dollars avoid float rounding at the cent.

### 11. Frontend: Preact + htm, no build step
The builder is a separate page from the generate form. It uses Preact + htm loaded as **vendored ES
modules**, so there's no Node toolchain. ADR 0001's vanilla JS stays for the generate form, which
gains template and brand pickers and dynamic fields.
- **Why:** The builder has a lot of shared state (revision head, settings, history, chat, preview
  grid, costs). Components keep that manageable without a build step.
- **Rejected:** Vanilla JS (state syncing gets messy). Alpine.js (weak for editor-like state).
  React + Vite (adds npm and a build to a Python project).

### 12. Brand kits: contracts fixed now, implementation in Phase 2
- **Brand model:** 5 core colours, optional overrides of derived colours, an optional font per role
  (curated family id **or** uploaded font file), and a logo.
- **Phase 2 storage:** `brands` table in SQLite plus `data/brands/<id>/` (logo, font files),
  consistent with templates. Existing `clients/<id>/brand.json` files get a one-time importer.
- **Phase 1:** keeps the file-based `clients/` loader, migrated to the new schema (decision 4), so
  generation keeps working with Pinespin.
- **Deferred to ADR 0003:** colour extraction algorithm (no AI), role suggestion heuristics, font
  upload handling, brand UI.

### 13. Testing
- **Unit:**
  - contract validator (one good and one bad sample per rule);
  - compiler (settings override AI CSS; slots filled and escaped);
  - colour derivation and contrast maths;
  - font resolution order;
  - manifest-driven field validation;
  - cost calculation checked against hand-calculated figures from a fixture price list;
  - revision/undo logic;
  - media path resolution (relative URI → path/URL, rejects absolute paths and `..`);
  - migrations.
- **Integration:** stress test in real Playwright on the seed template. Builder API with a **fake AI
  client** replaying recorded responses, including one that breaks the contract and triggers a retry.
- **End-to-end:** generate from a DB-stored published template with the migrated Pinespin brand.
- **No live AI calls in the test suite.** One opt-in smoke test (behind a marker) for a real round.

## Proposed layout (additions)

```
src/marketing_automations/
  builder/      # contract validator, compiler, settings→CSS, stress test, colour roles
  ai/           # Anthropic client wrapper, prompts, output schemas, image shrinking
  costs/        # price list loading, cost calculation, ai_calls repository
  storage/      # + template repository, migrations/
  fonts/        # curated woff2 files + catalog.json
  seeds/        # minimal_product converted to the contract
  static/       # + builder.html, builder/*.js, vendor/preact, vendor/htm
prices.toml
data/                   # = media_root by default (settings.py)
  templates/<id>/       # reference images
  builder/              # sample uploads
  runs/<run_id>/        # generated images
```
`settings.py` gains `media_root` plus the two resolver helpers (filesystem path and browser URL).
`templates/_shared/fit.js` moves into the package as compiler-owned code. The top-level `templates/`
folder is retired after the seed import.

## Consequences

- **Positive:**
  - Non-coders get free, instant controls for common changes and AI for the rest.
  - Generation stays deterministic and free.
  - Every template version that produced an image can be traced.
  - Costs are exact and auditable.
  - Brand-neutrality is enforced by the validator, not by convention.
- **Negative:**
  - The contract validator and compiler are the most complex new code, and the contract will need
    to grow as designs demand it.
  - The AI sometimes breaks the contract. Each retry costs money.
  - Brand-font overflow can only be found at generation time (until Phase 2 adds brand preview).
  - Templates live in git-ignored `data/`, so the owner must back up `data/` or use export.
  - Two models means two prompts to tune.
- **Deferred:**
  - Long-lived browser pool.
  - Decorative/background images in templates.
  - Editable price list in the UI.
  - Spending caps (out of scope by spec).
  - Everything in ADR 0003.

## Open points to settle during build

- Effort level per feature, and whether Sonnet edits are good enough (otherwise switch edits to Opus
  in config).
- The exact five preset palettes and the 30–50 curated fonts.
- Mix ratios for derived colours (`surface`, `muted_text`).
- Whether the retry-once rule should become retry-twice, based on how often contract violations
  happen.
