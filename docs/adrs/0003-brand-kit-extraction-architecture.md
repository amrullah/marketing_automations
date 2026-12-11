# ADR 0003: Architecture for Brand Kit Extraction and Brand Management

- Status: Accepted
- Date: 2026-12-11
- Related spec: [template-builder-and-brand-kit.md](../specs/template-builder-and-brand-kit.md) (Phase 2)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (decisions 4, 8, 10, 11, 12),
  [ADR 0001](0001-creative-pattern-library-poc-architecture.md)

## Context

Phase 1 (Template Builder and cost observability) is built and manually tested. Phase 2 lets the
owner set up a client's brand kit (colours, fonts, logo) from one of that client's own images,
without hand-editing `brand.json`.

ADR 0002 already fixed the contracts that Phase 1 templates depend on, and this ADR keeps them
unchanged:

- 5 core colour roles plus 5 derived roles, any of which a brand may override (0002 #4).
- A font per role (`heading`, `body`), with the template's default used when the brand has none and
  locked slots never overridden (0002 #3).
- Brands stored in SQLite, with files under `data/brands/<id>/` at media-relative URIs (0002 #8, #12).

ADR 0002 deferred the following to this ADR: the colour extraction algorithm, role suggestion,
font handling and the brand UI.

The Phase 1 code this builds on:
- Brands are still files: `clients/<id>/brand.json`, read by `brand/loader.py`.
- `runs.client` holds the brand id (e.g. `pinespin`).
- The builder preview can already render a template with a saved brand. It is visual only; the
  stress test never runs with brand fonts.
- `BrandFont` supports an uploaded font file (one file, one weight).

Constraints:
- AI only at design time; generation stays deterministic with no AI calls (0001, 0002).
- Colour extraction must not use AI: it is free and gives the same result every time (spec).
- Every AI call is priced from `prices.toml` and logged in `ai_calls` (0002 #10).
- Single owner (and possibly one assistant); a new client is roughly a monthly or rarer event.
  Target: a brand kit from one image in under 5 minutes.

Product decisions settled while drafting this ADR (the spec has been updated to match):
- **Full brand revisions** so every run can be traced to the exact brand it used.
- **Crop and eyedropper** on the reference image, because automatic role suggestion is often wrong.
- **Curated fonts only.** Font file upload is deferred.
- **"Suggest a font"** picks from the curated list only, and looks at an optional **text-area crop** that is
  separate from the colour crop (a colour crop often cuts out the lettering).
- **One logo per brand** (no light/dark variants).
- **No automated brand × template fit check.** The existing builder preview is the only check
  before generation.
- **Brand export/import** as a zip.

## Decisions

### 1. Storage: brands move to SQLite; `clients/` is retired
We store brands like templates. One storage place, revisions and cost attribution all follow the
same pattern.

- **Tables** (migration `0003_brands.sql`, via the existing `PRAGMA user_version` runner):
  - `brands`: `id`, `name`, status `draft | active | retired`, `current_revision_id` (nullable while
    draft), `created_at`, `updated_at`.
  - `brand_revisions`: `id`, `brand_id`, `parent_id`, source
    `create | edit | restore | import | seed`, `colors` (JSON: 5 core roles plus `overrides`),
    `fonts` (JSON: `{heading: font_id | null, body: font_id | null}`), `logo_uri`,
    `reference_image_uri` and `reference_thumb_uri` (nullable), `extraction` (JSON, decision 3),
    `note`, `created_at`.
  - `runs` gains `brand_revision_id` (nullable). `runs.client` keeps its meaning: the brand id.
    Existing rows get `NULL` ("unknown"), because we cannot prove which brand values they used.
- **Brand ids are slugs** (`^[a-z0-9_-]+$`) made from the name on creation, made unique (`acme`,
  `acme-2`) and never changed afterwards. Renaming changes only `name`. This keeps `pinespin` and
  every existing `runs.client` value valid, and keeps media paths readable.
- **Files** live under `brands/<id>/` relative to `media_root` and are **content-addressed**
  (`brands/<id>/logo-<sha256[:16]>.<ext>`, `brands/<id>/reference-<sha256[:16]>.<ext>`). A file is
  never overwritten or deleted, so every old revision still resolves. This replaces the
  `clients/<id>/assets` layout.
- **Seed:** `clients/pinespin/` moves to `src/marketing_automations/seeds/brands/pinespin/`
  (`brand.json` and logo). It is imported on first start with source `seed`, just as the
  `minimal_product` template seed is (0002 #8). A fresh checkout and the e2e test therefore still
  have a brand. Pinespin's existing overrides (`surface`, `muted_text`, `on_primary`) carry over, so
  it looks the same as before. The top-level `clients/` folder and `Settings.clients_dir` are removed.
- `brand/loader.py` becomes `storage/brands.py` (repository) plus `brand/resolve.py`, which turns a
  revision into `LoadedBrand` (a `ColorSet`, the logo path, curated `ResolvedFont`s). The compiler
  and engine keep consuming `LoadedBrand`, so the rendering path does not change.
- **Why:** This is what ADR 0002 #12 decided. Content-addressed files are what make immutable
  revisions possible (decision 2). Slug ids avoid rewriting `runs`.
- **Rejected:** keeping `clients/` as the source of truth (no revisions, no UI writes to a
  git-tracked folder); random hex ids (they would force a `runs.client` rewrite for Pinespin).
- **Test impact:** `tests/conftest.py`, `tests/test_brand.py` and `tests/test_e2e_render.py` read
  `clients_dir`. Moving them to the repository and seed, and deleting
  `test_missing_font_file_fails` (decision 5), changes existing tests, so it **needs the owner's
  explicit approval** before it is done (CLAUDE.md).

### 2. Brand revisions: every save creates an immutable revision that applies immediately
- A brand is edited in one form. **Save** validates the whole kit and creates a new revision, which
  becomes `current_revision_id` immediately. There is no draft head, no undo stack and no separate
  "publish" step.
- **History** lists revisions (date, note, colour swatches). **Restore** copies an old revision as a
  new revision with source `restore`, so history is never rewritten.
- **Generation and the builder preview** always use the current revision. Each run records
  `brand_revision_id` next to `template_id` and `revision_id`, so every image can be traced to
  exact template and brand versions.
- **Draft brands:** a `brands` row with status `draft` and no revision is created as soon as the
  user enters a name and uploads the reference image (decision 3). The "Suggest a font" cost
  (decision 6) then has a `brand_id` to attach to, even if the user never saves; abandoned
  sessions still cost money (spec). Drafts are hidden from the generate form and the builder, and
  shown in the brand list as "unfinished". They can be finished or retired.
- **Retire** hides an active brand from the generate form and the builder preview picker. Nothing
  is deleted, and past runs still resolve their revision.
- **Why:** Brands change rarely and are edited in one sitting, so the template-style
  head/published split (0002 #8) would add UI without benefit. Recording the revision on each run
  closes the gap where editing a brand made old runs impossible to explain.
- **Rejected:** template-style head + published + undo (more code, little value for a form);
  snapshotting brand JSON into each run (traceable, but no history or restore); no history (old
  runs become unexplainable).

### 3. Colour extraction: deterministic Pillow quantisation, with crop and eyedropper
**Intake.** One image (JPEG/PNG/WEBP, ≤ 5 MB), verified with the existing `ai/images.check_image`.
The original is stored, plus a 1024 px copy that is used for display and as the AI input.

**Algorithm** (`brand/extract.py`, Pillow only, no new dependency):
1. Apply EXIF orientation and convert to RGB. Pixels that are fully or mostly transparent are
   ignored.
2. Apply the optional **crop**, given as normalised `[x0, y0, x1, y1]` in the 0–1 range.
3. Downscale to a 256 px long edge with **nearest-neighbour** resampling. Averaging filters (box, Lanczos) invent
   in-between colours along every edge (navy + white became a grey-blue "secondary" in testing); nearest keeps
   real pixel colours.
4. `quantize(colors=16, method=MEDIANCUT, dither=NONE)`, which is deterministic for the same input.
5. Convert each cluster to CIE Lab (pure Python; only 16 colours). Merge clusters closer than
   ΔE76 10, and drop those under 0.5 % of the area.
6. Return up to **10 swatches** sorted by area: hex, area share, Lab lightness, chroma, and whether
   the swatch is a neutral (chroma < 12).

**Role suggestion** (heuristics; every role records `source: image | derived | fallback` so the UI
can show which ones are guesses):
- **background:** the swatch covering the most of the outer 5 % border ring (falling back to the
  largest swatch). This works for screenshots (page background) and for most ads. If the border ring is
  entirely transparent (a cut-out logo), background is white, marked `fallback`, and every swatch stays a
  brand-colour candidate.
- **text:** the swatch with the highest contrast against `background` that has at least 1 % of the
  area. If none reaches 4.5:1, black or white (whichever contrasts better), marked `fallback`.
- **primary:** the non-neutral swatch with the highest `area × chroma`, excluding `background`.
- **accent:** the highest-chroma non-neutral swatch at least 30° in hue away from `primary`,
  preferring small areas (accents are used sparingly).
- **secondary:** the next non-neutral swatch by area. If there is none, `primary` mixed 80 % towards
  `background`, marked `derived`.
- **No chromatic swatches at all** (a monochrome brand): `primary` becomes the darkest neutral
  that is not `text`, and `accent` becomes `primary`, both marked `fallback`.
- The constants (16 colours, ΔE 10, 0.5 %, chroma 12, 30°, 80 %) live in one `Tuning` dataclass in
  `brand/extract.py`. The build used synthetic images (owner's decision); `scripts/try_extraction.py` writes a
  local HTML report for a folder of real images, with every knob as a command-line option, for later tuning.

**Correction tools:**
- **Crop:** the user draws a box on the image, for example to exclude a product photo. The server
  re-runs extraction on that region; it is fast (≈ 50 ms) and costs nothing.
- **Eyedropper:** clicking the displayed image picks a colour in the browser (the average of a 3 × 3
  canvas area, to smooth JPEG noise) and assigns it to the selected role or adds it as a swatch.
  An eyedropper pick is user input, not extraction, so the "same result every time" rule does not
  apply to it.
- **Reassign:** click a swatch, then a role (no drag and drop needed). Any role can also be edited
  with a hex/colour picker.

**Traceability:** each revision's `extraction` JSON stores `extractor_version`, the crop, the text-area crop
(`font_crop`), the swatches and the suggested roles. The server recomputes it on save from the stored image and
crop (it is deterministic) rather than trusting the browser's copy. Later changes to the algorithm never alter how
an old revision is explained.

- **Why:** Ads are often dominated by the product photo and screenshots by white or grey. A
  quantiser cannot tell brand colours from photo colours, so fast correction (crop, eyedropper,
  one-click reassignment) is what makes the 5-minute target reachable, not a cleverer algorithm.
- **Rejected:** k-means (needs numpy or scikit-learn, and is non-deterministic unless seeded, for
  no clear gain at 16 colours); AI role suggestion (the spec requires extraction without AI);
  `FASTOCTREE` as the default (median cut is the conventional choice for palette extraction;
  octree is compared during tuning, see Open points).

### 4. Derived colours: shown, recomputed live, overridable
- The form shows the 5 core roles, then the 5 derived roles (`on_primary`, `on_secondary`,
  `on_accent`, `surface`, `muted_text`), each with an "auto" badge. Derived values are recomputed
  with the existing `builder/colors.resolve` whenever a core colour changes.
- **Overriding** a derived role turns its badge off and stores the value in `colors.overrides`.
  "Reset to auto" removes the override. This is the schema `BrandColors` already uses.
- There are no contrast warnings on save. `on_*` roles already choose the best-contrast candidate,
  and the builder's contrast check (0002 #4) still runs on templates.
- **Why:** this reuses the Phase 1 derivation and contract unchanged. The spec's "adjust any colour,
  reassign roles and override any supporting colour" maps directly onto it.

### 5. Fonts: curated list only; file upload is deferred
- A brand stores an optional curated `font_id` per role (`heading`, `body`). `null` means the
  template's default font, as resolved by 0002 #3.
- **Picker:** the curated catalogue (currently 34 families) grouped by category (serif, sans,
  script, display). Each entry is rendered as a sample in its own font, using the brand name as the
  sample text. The woff2 files are served read-only from a new `/fonts/` static route; the preview
  iframes keep using `data:` URIs.
- **Removed:** `BrandFont.family/file/weight/fallback`, the loader's font-file branch and
  `clients/<id>/fonts/`. `BrandFont` becomes just a `font_id`. The seed importer and brand import
  (decision 9) **reject** a `brand.json` that refers to a font file instead of dropping it silently.
- **Why:** this is the owner's decision. It also avoids a set of problems that need their own
  design: uploaded fonts often cover only one weight (Chromium then fakes bold, which looks poor and
  changes text width, making fit checks less reliable), commercial font licensing for ads, and
  validating untrusted font files.
- **Accepted consequence:** a brand whose real font is not in the curated list gets the closest
  curated match. Adding a family to the catalogue is a code change (woff2 files + `catalog.json`).

### 6. "Suggest a font": Claude Sonnet, curated matches only
- A button on the brand form, used only on request. The feature is `brand_font_suggest` (already
  an allowed value in `ai_calls.feature`), configured in `ai/config.py` like the other features:
  model `claude-sonnet-5-5`, its fallback model, effort `low` (env-overridable, tuned during build).
- **Request** (stateless): a cached system prompt containing the curated catalogue (id, family,
  category, weights) and instructions; the 1024 px copy of the reference image, cropped to the
  **text-area crop** if one is set (owner's decision: a separate box the user draws around the lettering, because
  the colour crop may cut the text out); the brand name.
- **Structured output:** `{heading: [{font_id, why}], body: [{font_id, why}], notes}`, at most 3
  entries per role. The schema restricts `font_id` to an **enum built from the catalogue**, and the
  tool checks it again. Structured outputs do not support `maxItems`, so extra entries are trimmed to 3 by the
  tool (not treated as invalid). Invalid output gets the same one automatic retry as template rounds
  (0002 #1); if that also fails, the user sees a plain-language message and nothing changes.
- **UI:** the suggestions appear as rendered samples beside the picker. One click applies a
  suggestion; nothing is applied automatically.
- **Cost:** logged in `ai_calls` with `brand_id` (draft or active), priced from `prices.toml`, and
  refused if the model has no price (0002 #10). Rough figure: about 1.5 k image tokens plus about
  3 k prompt tokens in and about 300 tokens out, so about 1–2 cents per call on Sonnet before caching.
  The brand form shows the cost of each call and a running total for the brand.
- **Why:** this is a narrow vision-classification task, so Sonnet is enough. Restricting answers to
  the catalogue means the suggestion can always be used immediately and never sends the user
  looking for a font they cannot use.
- **Rejected:** asking the model to also name the real font (owner's decision: risk of misleading
  guesses, and the result could not be used anyway without font upload); Opus (about double the
  cost for a classification task).

### 7. Logo: one file, sanitised
- **Required** for saving a brand, because templates' logo slot expects one (0002 #1). One logo per
  brand, with no light/dark variants.
- **Accepted formats:** PNG, WEBP, JPEG (verified with Pillow; ≤ 2 MB; ≤ 4000 px per edge) and SVG
  (≤ 512 KB).
- **SVG sanitisation** (`brand/svg.py`, stdlib `xml.etree`, allowlist based):
  - Reject entity declarations (`<!ENTITY`, or a DOCTYPE with an internal `[...]` subset). A plain public
    DOCTYPE, as Illustrator writes it, is removed instead of rejected: it is harmless (the parser never fetches
    external DTDs) and rejecting it would refuse many real client logos. *(Amended during build.)*
  - Keep only shape, path, text, gradient, pattern, group, `defs`, `symbol`, `use`, clip and mask elements, plus
    presentation attributes. A `<style>` element (common in Illustrator exports) is kept only if its CSS has no
    `@import`, `@font-face`, escapes or `url()` other than `#id`; `style` attributes get the same check.
  - Drop `<script>`, `<foreignObject>`, `<image>`, `on*` attributes, any `href` not starting with `#`, and any
    `url()` that does not point to `#id`.
  - Serialise the result again. Only the sanitised file is stored. The upload response lists what was removed
    (e.g. "an embedded picture"), so the user knows when a logo lost something visible.
- **Defence in depth:** `/media/brands/**` SVGs are served with
  `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'`. Playwright already
  blocks network requests (0002 #1).
- The form previews the logo on the brand's `background` and `primary` colours so the user can see
  how it looks on each.
- **Why:** SVG is the format clients usually send, but it can carry script and is served from the
  app's own origin. An allowlist is safer than a blocklist.
- **Accepted risk (owner's decision):** a dark logo on a dark brand background, or a light one on a
  light background, will be hard to see. The user must upload a logo that suits the brand's own
  background.
- **Rejected:** a main logo plus a reversed variant (not wanted now; see Deferred); raster-only
  logos (clients mostly supply SVG); cutting a logo out of the reference image (out of scope by spec).

### 8. Brand UI: a Preact page next to the builder
- A new page, `static/brands.html` plus `static/brands/*.js`, uses the same vendored Preact + htm
  as the builder (0002 #11), with no build step. Navigation links the generate form, the builder
  and brands.
- **Flow:**
  1. **List:** active, unfinished (draft) and retired brands.
  2. **New brand:** enter a name and upload an image. This creates the draft row and runs extraction.
  3. **Extraction screen:**
     - the image, with crop and eyedropper;
     - swatches and role slots (decision 3);
     - derived roles (decision 4);
     - font pickers with "Suggest a font" (decisions 5 and 6);
     - logo upload (decision 7);
     - a **live preview** of one chosen active template, rendered with the unsaved brand values.
  4. **Save:** creates a revision (decision 2).
  5. **Edit:** the same screen, prefilled from the current revision, with History and Restore.
     Uploading a new reference image re-runs extraction but keeps the current role values until
     the user applies the new suggestions.
- **Live preview:** `POST /api/brands/preview` takes `{template_id, brand: <inline colors/fonts/logo_uri>}`
  and compiles that template's **published** revision through the existing compiler. It is visual
  only and has no fit check (decision 10). Control changes are debounced at about 150 ms, as in
  the builder.
- **Builder preview:** the existing "Brand: …" option now lists active brands from the database
  and uses their current revision.
- **Generate form:** the brand picker lists active brands from the database.
- **Why:** this reuses the builder's stack and compiler. Previewing a template during brand setup
  is how a user sees whether the colours and fonts actually work.

### 9. Brand export/import as a zip
- **Export:** the current revision as a zip containing `brand.json` (`format`, `name`, `colors`,
  `fonts`), the logo and the reference image (if any). History is not exported, as with templates.
- **Import:** treated as untrusted input, with the same size limits as template import (30 MB zip,
  60 MB unpacked). It goes through the same validation as the form:
  - hex colours, and overrides only on derived roles;
  - `font_id`s present in the catalogue (unknown ids are rejected and named in the error);
  - the logo re-verified, and SVGs sanitised again.

  An import creates a **new** active brand (slug made unique) with revision source `import`. It
  never overwrites an existing brand.
- **Why:** `data/` is git-ignored, so export doubles as a backup and a way to move brands between
  machines. It matches template export (0002 #8).

### 10. Brand-font overflow: still found only at generation
- No automated brand × template fit check is added. The only checks before generation are the
  visual previews (builder brand preview, and the brand form preview in decision 8).
- At generation, a variation that overflows because of a brand font is **marked failed**, and the
  reason names the font (unchanged from 0002 #3).
- **Accepted risk (owner's decision):** ADR 0002 accepted this risk until Phase 2. It is now
  **permanent**. The narrower curated catalogue (decision 5) limits it, since the curated families
  have known widths and can be tried quickly in the preview.
- **Rejected for now:** a "Check against templates" button that runs the stress test with brand
  fonts on every active template (it would be free, since it uses Playwright and no AI); hiding
  failing template × brand pairs in the generate form (results go stale when either side changes).

### 11. Cost observability for brands
- `ai_calls` already has `brand_id` and the `brand_font_suggest` feature (0002 #10). No schema
  change is needed.
- The **brand form** shows the cost of each call and a running total for the brand. The **history
  view** gains a cost-per-brand table next to cost per template. Monthly totals already include
  every feature.
- Draft (abandoned) brands keep their costs.

### 12. Testing
- **Unit:**
  - extraction determinism: a fixed fixture image (and crop) gives exact, asserted swatches;
  - role heuristics on synthetic images: screenshot-like, ad-like with a product photo, monochrome,
    and a single-colour brand, including the `derived` and `fallback` markers;
  - Lab conversion and ΔE merging;
  - SVG sanitiser (one good and one bad sample per rule, plus entity/DOCTYPE rejection);
  - slug ids;
  - brand revision and restore logic;
  - `runs.brand_revision_id` recorded on generation;
  - brand export/import round trip and rejection cases;
  - migration `0003`;
  - seed import of Pinespin (same resolved colours as before).
- **Integration:**
  - brand API with the **fake AI client**, replaying a font suggestion, an invalid `font_id` that
    triggers the retry, and a refusal;
  - the brand preview endpoint rendering a published template with an inline brand.
- **End-to-end:** generate from a published template with a brand created through the API (not the
  seed), and check the run's `brand_revision_id`.
- **No live AI calls** in the suite. The opt-in smoke test (0002 #13) gains one real font suggestion.
- **Existing tests:** see the note in decision 1. Changes to existing tests are proposed to the owner
  and made only with explicit approval.

## Proposed layout (additions and changes)

```
src/marketing_automations/
  brand/
    models.py      # BrandColors (unchanged), BrandFonts = {heading, body: font_id | None}
    resolve.py     # revision -> LoadedBrand (ColorSet, logo path, curated fonts); replaces loader.py
    extract.py     # quantisation, Lab, swatches, role heuristics (no AI)
    svg.py         # SVG allowlist sanitiser
    service.py     # create/edit/restore/retire, font suggestion round, export/import
  ai/              # + font-suggest prompt and output schema
  api/brands.py    # brand + preview + export/import endpoints
  storage/
    brands.py      # brands / brand_revisions repository
    migrations/0003_brands.sql
  seeds/brands/pinespin/   # brand.json + logo (moved from clients/pinespin)
  static/          # + brands.html, brands/*.js
data/
  brands/<id>/     # content-addressed logos and reference images
```
`clients/` and `Settings.clients_dir` are removed after the seed move.

## Consequences

- **Positive:**
  - A brand kit is set up from one image without editing JSON. Extraction is free and deterministic.
  - Every run can be traced to exact template and brand revisions.
  - Crop and eyedropper keep extraction usable when the image is dominated by a product photo or
    by white space.
  - No new dependencies (Pillow, stdlib XML, and the existing Anthropic, Preact and Playwright stack).
  - Brands and templates now share one storage model, one media-path rule and one cost log.
  - Font suggestions are always usable, because they can only name curated fonts.
- **Negative:**
  - Brand-font overflow is still found only at generation, and this is now a permanent accepted risk.
  - A brand's real font is approximated by a curated one until font upload exists.
  - A single logo can be hard to see on some backgrounds.
  - Role heuristics will often be partly wrong, so the user is expected to correct them.
  - Moving brands out of `clients/` changes existing tests and needs owner approval.
  - Brands, like templates, live in git-ignored `data/`, so backups rely on export or copying `data/`.
- **Deferred:**
  - Brand font file upload (needs its own ADR: weights or variable fonts, licence confirmation,
    validation with fontTools).
  - Light and dark (reversed) logo variants, with automatic selection.
  - An automated brand × template fit check.
  - Contrast warnings on brand save.
  - Several reference images per brand.
  - AI help with colour roles.
  - Cutting a logo out of a screenshot (out of scope by spec).

## Open points to settle during build

- Tune the extraction constants (cluster count, ΔE merge threshold, minimum area, neutral chroma
  threshold, accent hue gap) against about 10 real client images.
- Whether median cut beats `FASTOCTREE` on gradients and photos in practice (`try_extraction.py --octree`).
- Primary is chosen by area × chroma, so a small, very saturated block can beat a larger, duller brand colour;
  check this against real images.
- Whether font suggestions improve if the catalogue gains a one-line visual description per family.
- The SVG element and attribute allowlist, checked against real client logos.
