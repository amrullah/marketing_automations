# Spec: Generate Page — Live Preview, Instant Checks and AI Critique

Status: Built · Date: 2026-12-17 · Follows: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 1) · Builds on product decisions in [ADR 0004](../adrs/0004-undo-and-edit-history.md) · Architecture: [ADR 0005](../adrs/0005-generate-page-preview-and-critique.md)

## Why

Today the owner fills in the Generate form blind. The creative is only seen after generating, and
nothing says whether it is good. Clients expect superbly made creatives, so weak hooks, long CTAs or
crowded text must be caught **before** a creative goes out. The Generate page also has no way to ask
the AI for a critique (Template Builder does), and no preview (Template Builder and Brand Kits do).

Goals:

- See the creative while filling it in.
- Judge it: is it enticing enough to make a viewer click, without feeling excessive?
- Fix weak copy quickly, and undo the fix if it was not better.

The critique is an informed opinion, not evidence. There is no performance data behind it yet (the
next cycle's topic).

## Who uses it

The agency owner only. Clients never see the critique. Volume is **10–15 creatives a week** with two
clients.

## Key decisions

- **Live preview** shows the full creative: the chosen brand's colours, fonts and logo, the product
  image and the copy as typed. It updates as the owner types. It is compiled exactly like the
  generated image, and in Chrome or Edge it matches it (what you see is what you get). In other
  browsers a note says line breaks may differ slightly (ADR 0005).
- **One creative per draft.** A draft holds one set of copy, and generating it produces one image.
  For alternatives, the owner uses **Edit a copy** or starts another draft (ADR 0005).
- **Two kinds of review:**
  - **Instant checks:** free, rule-based, update as you type.
  - **AI review:** on demand, of the creative as the viewer will see it, so it can judge text over
    the product photo, contrast, crowding and overflow.
- **Instant checks warn and never block.** One global set of limits, edited by the owner on a
  **settings screen**. No limits per brand, and no blocking with override.
- **The AI review is a button, not automatic,** because it costs money. Its cost is shown and logged
  like every other AI call.
- **The AI review uses a fixed rubric:** hook, call to action, visual style, amount of text, and
  "too pushy?". Each item gets a short verdict. Where useful, an item also gets a concrete **copy
  suggestion**. This keeps the critique from becoming generic advice.
- **Apply copy suggestions only.** Layout and visual remarks are advice; the owner acts on them in
  Template Builder. Applying layout suggestions is parked.
- **Applying is undoable.** One apply can change several fields, and one undo reverses all of them.
- **Creatives are saved drafts** (ADR 0004):
  - A draft is saved when the owner first changes anything after picking a brand and a template.
  - A draft survives a reload and has undo and redo, including keyboard shortcuts.
  - Generating closes the draft. A generated creative is a read-only record of what was sent.
  - To tweak a generated creative, the owner uses **Edit a copy**, which starts a new draft.
- **Whether suggestions are kept is recorded** at generate (kept, undone, or edited after applying),
  so we can tell if the critique is useful. This is not shown to the owner in v1.

## Flow

1. The owner picks a brand and a template, then fills in that template's fields (as today).
2. The preview appears and updates as they type. Instant-check warnings appear next to the fields
   they concern.
3. Optionally, the owner presses **Ask the AI to critique**. The rubric results appear, with their
   cost.
4. For each copy suggestion, the owner can **apply** it. The preview updates. They can undo (and
   redo) at any time.
5. The owner generates. This produces one image from the draft. The draft is closed and linked to
   the run.
6. To change a generated creative later, the owner presses **Edit a copy**.

## Requirements

**Preview**

- Shown on the Generate page once a brand and a template are chosen.
- Reflects every change to copy, product image, brand and template.
- Overflow or cut-off text is visible in the preview, as it would be in the result.

**Instant checks**

- Checks the length of the hook (headline), the length of the CTA, and the total amount of text
  against the global limits, counted in words. Defaults: hook ≤ 7 words, CTA ≤ 3 words, total
  ≤ 20 words.
- A warning says which field, which limit, and by how much it is exceeded.
- Warnings never stop the owner from generating.
- The owner can view and change the limits on a settings screen. Changes apply to all brands and
  templates.

**AI review**

- Triggered only by the button. Reviews the current state of the draft, so reviewing again after
  edits gives a fresh result.
- Returns one verdict per rubric item. Each verdict says whether it is fine or needs work, and why
  in a sentence or two.
- Copy suggestions name the field, the current text and the suggested text.
- The owner can apply a suggestion on its own, or several at once.
- Shows what the review cost. If the review fails, the owner is told and the draft is unchanged.

**Drafts**

- A **Continue** list on the Generate page shows the 10 most recently edited open drafts (brand,
  template, last edited) so the owner can resume one. The owner can archive a draft and reopen it
  from the archive. Drafts are never archived automatically.
- Undo and redo cover applied suggestions and the owner's own typing. Inside a focused text field,
  the browser's native undo still applies.
- A generated creative cannot be edited, only copied.
- If a template is republished while a draft is open, the owner is shown any fields that no longer
  fit; nothing is silently dropped.

## Out of scope

- Applying layout suggestions from the critique (parked).
- Dragging elements or editing styles on the Generate page (Task 2 covers Template Builder; one-off
  per-creative layout tweaks are parked).
- Instant-check limits per brand.
- Brand-specific template copies (Task 4) and image cleanup (Task 5).
- AI writing the copy from scratch, batch variations, other sizes, publishing and approval.
- Showing owners the kept/undone rate. It is only recorded.
- Critique based on real ad performance (next cycle's topic).
- Client-facing critique or sharing.

## Acceptance criteria

- With a brand and a template chosen, the preview shows the creative and updates as the owner edits
  any field.
- The generated image is identical to the last preview shown in Chrome or Edge. In other browsers
  the page shows a note that the preview may differ slightly.
- A hook, CTA or total text over a limit shows a warning, and generating is still possible.
- Changing a limit on the settings screen changes the warnings for every brand and template.
- Pressing **Ask the AI to critique** returns a verdict for each of the five rubric items and shows
  the cost; the call appears in the cost log.
- Applying a suggestion changes the preview; one undo restores the previous copy, and redo
  reapplies it. Undo and redo still work after a page reload.
- Reloading the page mid-edit loses nothing; the draft is in the **Continue** list.
- After generating, the draft is read-only. **Edit a copy** opens a new draft with the same values.
- For every generated creative with applied suggestions, each suggestion is recorded as kept, undone,
  or edited after applying.
- Existing behaviour of generating without ever using the review still works.

## Success looks like

- The owner spots and fixes weak hooks and CTAs before generating, instead of after.
- Applied suggestions are kept more often than they are undone. If most are undone, the critique
  needs rework.
- The preview is trusted enough that the owner stops generating just to see the result.

## Open questions for architecture

All answered in [ADR 0005](../adrs/0005-generate-page-preview-and-critique.md).

- What input do the instant checks and the AI review each need (HTML preview or rendered image),
  given token cost? How is the preview guaranteed to match the generated output exactly?
- How fast can the preview update as the owner types, and does that need a different rendering
  approach from the final generation?
- Does the Generate page move to Preact + htm to hold draft state, undo and redo, and the critique
  panel?
- How is the rubric result structured so each copy suggestion maps to a field and can be applied
  mechanically?
- How are draft reloads, republishing of a template during an open draft, and the size of the
  **Continue** list and automatic archiving of old drafts handled? (See the open points in ADR 0004.)
- Where do the global instant-check limits live, and what are sensible defaults for hook, CTA and
  total text?
- How does a review attach its cost to a draft in the cost log?
