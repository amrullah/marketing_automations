# Spec: Template Builder & Brand Kit

Status: Phase 1 built · Phase 2 built · Date: 2026-12-10 (Phase 2 revised 2026-12-11) · Follows: [creative-pattern-library-poc.md](creative-pattern-library-poc.md) · Architecture: [ADR 0002](../adrs/0002-template-builder-architecture.md), [ADR 0003](../adrs/0003-brand-kit-extraction-architecture.md) · Changed by: [complete-first-drafts](../improvements/2026-12-28-complete-first-drafts.md), [buttons-move-as-one](../improvements/2026-12-29-buttons-move-as-one.md)

## Why

The PoC showed that one template can turn content into finished, post-ready images. But user feedback
was clear: **making or changing a template requires HTML and CSS knowledge**, which makes the tool
useless for non-coders. Users asked for:

- An easy way to customise templates (fonts, product image placement, etc.) and eyeball the result on
  a webpage.
- A way to extract a brand's colours and fonts from a reference image.

This spec covers both, as two separate use cases:

1. **Template creation and tweaking** — building reusable, brand-neutral templates without code.
2. **Brand kit extraction** — capturing a client's colours, fonts and logo from one of their own
   images.

## Who uses it

The agency owner, and possibly a non-technical assistant. Clients never use the tool directly.
New templates are expected **roughly weekly**, so ease of use matters more than power-user features.

## Key decisions

- **Templates are brand-neutral.** A template is a reusable layout. When images are generated, the
  chosen client's brand kit supplies colours and logo, and its fonts replace the template's default
  fonts, except where the template locks a font (e.g. a decorative display font).
- **Multiple brands are in scope.** Each client has their own brand kit.
- **Feedback is given through simple controls *and* chat.** Common changes (font, sizes, positions,
  alignment) never require typing a request to the AI.
- **One reference image per upload**, max ~5 MB. Images are automatically shrunk before any AI sees
  them, to keep cost predictable.
- **Every AI call's cost is visible.** Dollar cost is calculated by the tool from a price list, never
  estimated by the AI.
- **Portrait 1080 × 1350 only**, as in the PoC.

## Phasing

- **Phase 1:** Template creation and tweaking (the Template Builder), plus cost observability.
- **Phase 2:** Brand kit extraction and brand management.

Until Phase 2, existing hand-made brand kits (e.g. Pinespin) continue to be used for generation.

---

## Phase 1 — Template Builder

A single webpage where a user creates a new template or edits an existing one, with a live preview
that updates as they work.

### Starting a template

The user chooses how to start:

- **From a reference ad image** — usually an ad found on Pinterest, a stock site or elsewhere,
  unrelated to any client. It is treated as **inspiration** (layout, composition, mood), not
  something to copy exactly.
- **From a text prompt** — describing the design they want.
- **From an existing template** — duplicating it as a starting point.

In all cases, the user also picks a **style** for the template, which shapes the first draft and the
content fields it needs. Initial styles:

| Style | What it emphasises | Typical fields |
|---|---|---|
| Minimal product showcase | Product as the hero | Product image, headline, offer, CTA |
| Product benefits | 2–4 reasons to buy (a fixed number, chosen per template) | Product image, headline, benefit points, CTA |
| Social proof | Customer praise | Product image, testimonial quote, customer name, star rating, CTA |
| Offer / sale | A discount or promo code | Product image, offer, promo code, CTA |
| Bold typography | A big statement, text-led | Headline, sub-headline, CTA, small product image |

Content fields come from a fixed list (headline, sub-headline, offer, promo code, CTA, testimonial,
customer name, star rating, benefit points, product image). The AI cannot invent new kinds of field.

The template also states whether its product image is meant to be a **cut-out** (transparent
background) or a **photo** (with background), since background removal is out of scope.

The system produces a first draft from the starting point and style.

### Refining the design

**Simple controls** for the common changes, no AI involved:

- Default fonts (pick from a curated list) and text sizes. A font can be **locked** so a brand's
  fonts never replace it.
- Maximum text length per field
- Product image position and size (e.g. position presets plus a size slider)
- Logo position
- Text alignment and spacing
- Showing or hiding optional elements

**Chat** for anything the controls don't cover, e.g. "add a soft shadow under the product" or "make
it feel more premium". Each chat request produces a revised design.

**"Suggest improvements" button** — optionally asks the AI to critique the current design and
propose fixes, which the user can accept or ignore.

**Undo and history** — every change creates a step the user can go back to.

### Previewing

- **Colour themes:** 4–5 **preset palettes** the user can switch between with one click, plus an
  option to see all of them side by side. The purpose is to confirm the template looks good no
  matter which brand's colours it later receives.
- **Sample content:** the preview starts with built-in sample product images (cut-out or photo, to
  match the template) and sample text for the chosen style. The user can type their own text or
  upload a product image to try it out.
- **Text-length stress test:** the preview can show the design with short, long and maximum-length
  text (the per-field maximum set in the controls), so overflow problems are visible before saving.
  The stress test uses the template's default fonts.
- **Contrast check:** text that is hard to read in any preset palette is flagged as a warning.

### Saving and managing templates

- Saving runs the stress test. If it fails (text overflows or gets cut off), the save stops and
  shows the results, and the user decides: fix the template or **save anyway**.
  Contrast warnings do not block saving.
- The user names the template on save. It then **immediately appears in the generate form**.
- Work in progress is kept as a draft. Changes to a saved template reach the generate form only when
  it is saved again, so a half-finished edit is never used for generation.
- The generate form adapts to the template: it asks only for the fields that template uses (hidden
  optional elements are not asked for), and enforces each field's maximum length.
- Saved templates can be **edited** (re-opened in the builder), **duplicated**, **renamed** and
  **retired** (hidden from the generate form, not deleted).
- The reference image, if any, is kept with the template for future reference.
- The existing PoC template ("Minimal product showcase") must be editable in the builder like any
  other.
- Templates can be **exported and imported** as a single file, which also serves as a backup.

### Generating images (changes to the existing form)

- The user picks a **template** and a **brand**, then fills in that template's fields.
- Everything else works as in the PoC: one submit produces 2–3 variations on one results page.
- If a brand's font makes text overflow (which the stress test cannot catch, since it uses the
  template's default fonts), that variation is **marked failed** with the reason, as in the PoC.
- Each run records which saved version of the template it used.

---

## Cost observability (Phase 1, extended in Phase 2)

- Every AI call is logged with: when, which feature (template creation, improvement suggestions,
  brand extraction), which model, tokens sent and received, and dollar cost.
- **Dollar cost is calculated by the tool** from a **price list the owner maintains** (per model:
  prices for input, output and cached tokens). When a provider changes prices, the owner updates the
  list. Each logged call keeps the prices it was charged at, so past figures stay checkable after a
  price change.
- An AI call is not made if its model is missing from the price list.
- **In the builder:** cost of each round, plus a running total for the current template.
- **History view:** cost per template, and totals per month.
- Abandoned sessions are included; they still cost money.
- No hard spending limit or round limit.

---

## Phase 2 — Brand Kit Extraction

### Creating a brand kit

1. The user creates a brand (client name) and uploads **one** image from that client — a past ad or
   a website screenshot.
2. **Colours** are pulled out automatically **without AI** (free, and the same result every time).
   The tool suggests which colour plays which role:
   - Primary, secondary, accent, background, text

   From these, the tool works out the supporting colours automatically: readable text colours on
   top of primary, secondary and accent, a surface colour and a muted text colour.
3. Suggested roles will often be partly wrong (a product photo or a white page can dominate the
   image), so the user corrects them quickly:
   - **crop** the image to a region (e.g. leaving out the product photo); colours are pulled out
     again from that region only;
   - **eyedropper:** click anywhere on the image to pick a colour;
   - **adjust any colour, reassign roles and override any supporting colour** before saving.

   Roles the tool had to guess (not found in the image) are marked as such.
4. **Fonts** (optional: if a brand has no font for headings or body text, templates use their own
   default fonts). The user picks the closest match from the **curated font list**, shown grouped
   by style (serif, sans, script, display) with a sample of each. Uploading the brand's own font
   file is **not** part of this phase.

   An optional **"Suggest a font"** button uses AI to pick up to 3 close matches from the curated
   list, based on the image. The user can mark a **text area** on the image (separate from the colour
   crop) so the AI looks at the lettering only. It costs money only when used.
5. **Logo** is uploaded as its own file (one logo per brand). It should suit the brand's own
   background colour.
6. A live preview shows a chosen template with the brand's colours, fonts and logo while editing.
7. On save, the brand appears as a choice in the generate form.

### Managing brands

- Brand kits can be viewed, edited, renamed and retired (hidden, never deleted).
- **Every save creates a new version** of the brand. Older versions can be viewed and restored.
  Each generation run records which brand version it used.
- Brand kits can be **exported and imported** as a single file, which also serves as a backup.
- The builder's preview can also show a template using a saved brand kit, alongside the preset
  palettes. This visual preview is the only way to spot a brand font that overflows before
  generation; there is no automated check.
- Existing hand-made brand kits (e.g. Pinespin) are imported and keep their current look.

---

## What success looks like

- A non-coder creates a new, usable template in **under 15 minutes** without seeing any code.
- Images generated from builder-made templates are good enough to post, or need only light tweaks:
  no overflow, brand applied correctly.
- (Phase 2) A new client's brand kit is set up from one image in **under 5 minutes**.
- The cost of every template and brand kit is visible to the cent, and the figures can be checked
  against the price list.

## Explicitly out of scope (for now)

- The visual inspiration library (browsing or searching saved references).
- Closely copying a reference ad. References are inspiration only.
- AI copywriting for real ads. The builder uses sample text only.
- Multiple output sizes (square, story).
- Cutting a logo out of a screenshot, or removing product photo backgrounds.
- Uploading a brand's own font files (Phase 2 uses the curated font list only).
- Light and dark versions of a logo.
- An automated check of a brand against every template (brand font overflow).
- Spending caps, round limits or budget alerts.
- User accounts, permissions, team collaboration, client access.
- Approval workflow, scheduling, publishing, n8n integration.

## Open assumptions to confirm during build

- The initial style list above is enough for Phase 1; more styles can be added later.
- 4–5 preset palettes are enough to show whether a template works for any brand.
- The curated font list is around 30–50 fonts.
- The ~5 MB upload limit fits typical screenshots and saved ads.
- A failed stress test is a warning the user can override, not a hard block.
- A fixed number of benefit points per template (rather than 2–4 per run) is flexible enough.
- Marking brand-font overflow as failed (rather than falling back to the template's font) is
  acceptable, with the visual brand preview as the only check before generation.
- The curated font list is close enough to most clients' real fonts that font upload can wait.
