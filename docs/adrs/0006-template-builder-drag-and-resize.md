# ADR 0006: Template Builder — Drag to Move and Resize Elements

- Status: Accepted
- Date: 2026-12-18
- Related spec: [template-builder-drag-and-resize.md](../specs/template-builder-drag-and-resize.md)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#1 template format, #2 settings
  layer, #7 preview and stress test, #8 revisions),
  [ADR 0004](0004-undo-and-edit-history.md) (#1 one revision per gesture, #2 redo, #7 pruning),
  [ADR 0005](0005-generate-page-preview-and-critique.md) (#3 `app_settings`)

## Context
The spec lets the owner drag and resize every element in the builder preview. The questions it
leaves to architecture are answered by what exists today:
- **Layout lives in AI-written CSS.** Positions and sizes come from `template_revisions.css`
  (flex columns, fixed `width`/`height` on text slots). The tool's `settings` layer covers only
  fonts, the product image (preset, `offset_x`, `offset_y`, `scale`) and the logo (`corner`,
  `margin`, `height`). The compiler emits it as unlayered CSS after the AI's `@layer ai`, so it
  always wins (ADR 0002 #2).
- **Text fits by shrinking.** `fit.js` lowers the font from `max_size` down to `min_size` until the
  text fits its box, and the stress test fails a render when it still doesn't fit at `min_size`
  (ADR 0001 #3, ADR 0002 #7). The spec says a resized box must never silently shrink the text.
- **History is mostly decided.** ADR 0004 fixes one revision per gesture (source `drag`), nudges
  grouped after 1 s idle, redo, and pruning to 100 revisions. None of it is built for templates yet.
  `template_revisions.source` has a `CHECK` constraint that doesn't allow `drag`.
- **The preview is a sandboxed iframe** (`sandbox="allow-scripts"`, no same-origin access),
  compiled by the server with the same compiler as generation.

## Decisions

### 1. Layout model: offset and size overrides per text element
- `TemplateSettings` gains `layout`: a map from slot name to `{dx, dy, w, h}`.
  - `dx`, `dy`: offset in canvas px from where the template places the element.
  - `w`, `h`: optional box size in canvas px.
  - An element with no entry is untouched. Existing templates have an empty `layout`, so they open
    and generate exactly as before.
- **Compiled** in `_slot_css` as unlayered CSS after the AI's layer:
  `transform: translate(dxpx, dypx)` plus `width`/`height` when set.
- **Applies to every slot element:** headline, sub-headline, offer, promo code, CTA, testimonial,
  customer name, star rating and benefit points. The product image and logo follow decision 2.
- **Controls:** each element's controls show the offset and size as numbers and have a "reset
  position" action that removes the entry. Dragging writes the same values; typing them moves the
  element. There is one set of values (spec).
- **AI:** the current `layout` is part of the settings sent with every round, and the AI may change
  it through `settings_patch` (`deep_merge`, as today). The prompt's settings schema gains `layout`.
  A re-layout by the AI is one `ai_edit` revision and so one undo.
- **Why:** an offset never takes the element out of the flow, so its siblings don't jump when the
  owner starts dragging. It works on any layout the AI wrote, and it matches how the product image
  already moves (ADR 0002 #2).
- **Rejected:**
  - *Absolute canvas coordinates, pinned per element:* the controls would show exact coordinates,
    but pinning removes the element from its flex column and the siblings jump at the first drag.
  - *Pinning every element at the first drag:* nothing jumps, but the AI's CSS layout stops
    mattering, chat can only change layout through the layout values, and elements the AI adds later
    sit outside the pinned layout.
- **Accepted risks:**
  - Offsets are relative, so after an AI re-layout they apply to the new position. The owner can
    undo the revision or reset the element.
  - An unlayered `transform` on a slot replaces any `transform` the AI gave that slot.

### 2. Product image and logo: reuse their existing fields
- **Product image:** dragging writes `offset_x`/`offset_y`; resizing writes `scale`. All handles
  scale proportionally, so the aspect ratio is kept. The position preset stays and the offset adds
  to it, as today.
- **Logo:** gets new `offset_x`/`offset_y` that add to its `corner` and `margin`. Resizing writes
  `height`; the aspect ratio is kept.
- Existing minimum sizes stay (`scale` 0.3 and up for the image).
- **Why:** one set of values per element, with no migration. Existing templates, controls, compiler
  CSS and tests stay valid.
- **Rejected:** *moving every element, image and logo included, into one `layout` map:* it's the
  most uniform model, but it rewrites the image and logo controls, the compiler CSS and their
  tests, for no gain the spec asks for.

### 3. Text size: an explicit fixed-size mode per text slot
- `SlotSettings` gains `fit: "shrink" | "fixed"`, default `"shrink"`, so existing templates are
  unchanged.
- **Resizing a text box** (edge handles) or **scaling with a corner handle** sets the slot to
  `fixed`:
  - The server enforces `min_size == max_size` for a fixed slot, and the controls show one "Font
    size" instead of the Max/Min range.
  - An edge resize keeps the font size. A corner resize changes it. The size stays within the
    existing 6–400 range.
  - The size a slot becomes fixed at is the size the preview currently shows for it. If that is
    not available, it is `max_size`.
- **`fit.js` and the stress test do not change.** With `min_size == max_size`, `fit.js` can't
  shrink the text but still reports `fits: false`, so the stress test flags overflow and the owner
  keeps the "save anyway" choice. The box never grows by itself.
- **Back to shrink-to-fit:** the owner switches the slot back to `shrink` in the controls. `min_size`
  then returns to half of `max_size` (at least 6).
- **Per-field maximum length** still applies. A small fixed box will fail the stress test at "max"
  length. The owner can lower the maximum length, or save anyway.
- **Why:** text never shrinks silently, and the spec's overflow flow is reused. The mode is visible
  and reversible. It costs one setting.
- **Rejected:**
  - *Locking silently on resize, with no visible mode:* least UI, but the owner can't tell the slot
    is locked and can only get shrink-to-fit back by editing the sliders.
  - *Keeping shrink-to-fit and warning when text shrank:* it contradicts "never silently shrunk"
    and "font size unchanged" on edge resize.
- **Accepted risk:** a fixed slot overflows on the Generate page when the copy is longer than the
  sample. The instant checks warn about word counts, and the stress test covers the maximum length.

### 4. History: the `drag` source, template redo and pruning
- **Migration `0005`:** rebuilds `template_revisions` without the `CHECK` on `source`. The allowed
  values become a code-side enum: the existing ones plus `drag`. Future sources need no rebuild.
  The migration keeps all rows and ids and runs with foreign keys off, then checks them.
- **Gestures** follow [ADR 0004 #1](0004-undo-and-edit-history.md):
  - A completed drag or resize commits one revision with source `drag`.
  - The existing `PUT /templates/{tid}/controls` accepts an optional `source` limited to `controls`
    and `drag`.
  - While the pointer is down, the browser holds the values as a draft, as it does for sliders.
    Arrow-key nudges update the draft at once and commit one `drag` revision after 1 s idle.
- **Redo and pruning are built in this task**, as specified in ADR 0004 #2 and #7:
  - `POST /templates/{tid}/redo` and the Cmd/Ctrl+Shift+Z shortcut in the builder, with the
    shortcut rules of ADR 0004 #2.
  - Pruning runs inside the same transaction as `add_revision`. This settles the open point in ADR
    0004.
  - Arrow keys nudge the selected element only when focus is not in an input, textarea or the chat.
- **Why:** drags create many revisions, and the spec requires undo and redo to cover them. Building
  pruning now keeps history bounded from the first drag.
- **Rejected:**
  - *Keeping the `CHECK` and adding `drag`:* it still needs a rebuild now and another one for every
    later source.
  - *Redo now, pruning later:* history would grow without bound until the later task.
  - *Reusing source `controls` for drags:* History couldn't tell drags from slider edits, and it
    contradicts ADR 0004 #1.

### 5. Aid defaults: global `app_settings` values
- **Key `layout_aids`** in `app_settings` ([ADR 0005 #3](0005-generate-page-preview-and-critique.md)),
  all in canvas px:

  | Value | Default |
  |---|---|
  | `snap_px` | 8 |
  | `nudge_px` | 1 |
  | `nudge_shift_px` | 10 |
  | `min_box_px` | 40 |
  | `safe_margin_px` | 40 |

- **Defaults** are defined in code and used until the owner saves.
- **API:** `GET` and `PUT /api/settings/layout-aids`, with integer range validation. The `/settings`
  screen gets a section for them. The builder loads the values once when it opens.
- Snap distance is in canvas px, whatever the preview's scale.
- **Why:** the owner can tune the feel of dragging after real use, in the UI, with no code change.
  It reuses the table and screen that ADR 0005 added.
- **Rejected:**
  - *Constants in code:* simplest, but any tuning needs a code change.
  - *Per-template values:* they would grow every revision, and nothing in the spec needs them.

## Consequences

- **Positive:**
  - Dragging works on any template, old or new, without moving anything until the owner moves it.
  - One set of values per element. Controls, drag, nudge and AI all write the same settings.
  - Overflow, "save anyway" and the stress test work as they do today, since `fit.js` is unchanged.
  - Undo, redo and bounded history ship together and are reusable by brand copies (ADR 0004 #3).
- **Negative:**
  - The scope is large. The task includes redo, pruning and a table-rebuild migration, as well as
    the dragging UI.
  - Offsets are relative, so an AI re-layout can displace a hand-placed element. Undo is the
    remedy.
  - Controls show offsets, not canvas coordinates.
  - Fixed text can overflow on Generate when the copy is longer than the sample.
  - Pruning adds deletion code (ADR 0004). It needs careful tests.
  - There is no builder UI test today, so one has to be added.
- **Deferred:**
  - Touch and mobile, multi-select, rotation, layers and grouping (spec out of scope).
  - Per-creative layout tweaks on the Generate page, and brand-specific copies (tasks 4 and later).
  - Snapping to a grid, and per-template aid values.

## Open points to settle during build
- **Preview interaction:** the preview iframe has no same-origin access. The build must decide how
  the page learns each element's rectangle and rendered font size (for example a small script in the
  preview document that reports them with `postMessage`), how pointer movement maps to canvas px
  through the preview's scale, and how the selection overlay, handles and guides are drawn. The
  preview must stay identical to the generated image (ADR 0005 #1).
- **Warnings:** safe-margin and overlap checks use the measured rectangles, in the browser. They
  are information only and never block saving.
- **Logo offset:** how `offset_x`/`offset_y` combine with `corner` and `margin` in the compiled CSS.
- **Migration safety:** foreign keys from `ai_calls`, `runs` and `templates` to
  `template_revisions` during the rebuild.
- **Tests:** existing undo and template tests must keep passing unchanged (CLAUDE.md). New tests
  cover the layout compile, `fit: "fixed"`, redo, pruning, the migration, `layout_aids` and a
  Playwright test of dragging in the builder.
- **AI prompt:** the settings schema and examples in `ai/prompts.py` gain `layout`, and the tests
  with the fake AI cover a `settings_patch` that moves an element.

## Build notes (deviations and settled points)
- **Preview interaction:** the compiled preview document posts each `[data-slot]` rectangle and font
  size to the parent with `postMessage`. It does so only when the request carries a `token`
  (`CompileInput.report_token`), so the Generate preview stays byte-identical. The builder uses the
  token to ignore reports from superseded loads. The overlay, handles and guides are drawn in the
  parent page (`static/builder/overlay.js`, pure maths in `layout.js`).
- **Migration:** nothing references `template_revisions` by foreign key, so `0005` is a plain
  create / copy / drop / rename with no `PRAGMA foreign_keys` change.
- **Logo:** `offset_x`/`offset_y` compile to a `transform: translate(...)` added only when non-zero.
  Resizing writes `height` only, so the logo does not keep a chosen opposite edge fixed. No logo
  controls for the offsets exist yet; dragging writes them.
- **Warnings:** the overlap check includes the product image, so text over the photo shows the
  informational warning (as the spec allows).
- **Snapping** applies only along an axis the pointer moved on.
- **`layout-aids`** routes live in the creatives router, beside `instant-checks`.
- **Not automated:** the feel of snapping and handles. The "saved layout matches the generated
  image" test checks that the layout CSS is in the preview and run documents, not a pixel match.
  No live-AI test was run.
