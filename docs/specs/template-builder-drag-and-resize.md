# Spec: Template Builder — Drag to Move and Resize Elements

Status: Built · Date: 2026-12-18 · Follows: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 2) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md) · Builds on product decisions in [ADR 0004](../adrs/0004-undo-and-edit-history.md) · Architecture: [ADR 0006](../adrs/0006-template-builder-drag-and-resize.md) · Changed by: [buttons-move-as-one](../improvements/2026-12-29-buttons-move-as-one.md)

## Why

Building a template in Template Builder is trial and error. "Ask the AI for changes" often misses
what the owner has in mind, mostly when **moving** an element and then **resizing** it. The simple
controls (position presets, size slider) help, but they are coarse: the owner cannot put the
headline exactly where they see it in their head.

Dragging fixes the failure directly: the owner puts an element where it belongs, instead of
describing it in words and hoping the AI understands.

Goals:

- Place and size any element exactly as intended, without chat rounds.
- Leave the AI chat for what it is good at: style and mood, not coordinates.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser. New templates are
built **3–5 times a week**, so every improvement pays off weekly.

## Key decisions

- **Every element is draggable and resizable:** each text field (headline, sub-headline, offer,
  promo code, CTA, testimonial, customer name, star rating, benefit points), the product image and
  the logo.
- **Resizing text does two things:**
  - **Edge handles** change the size of the text box. Text wraps inside it. Font size is unchanged.
  - **Corner handles** scale the font size together with the box.
- **Drag and the existing controls are one thing.** Dragging updates the simple controls (position,
  size, font size), and the controls and the AI chat move the element on the preview. There is a
  single set of values per element, never two that can disagree.
- **A resized text box is respected.** Text that does not fit is flagged as overflow by the existing
  stress test, with the usual save-anyway choice. The text is never silently shrunk, and the box
  never silently grows.
- **The AI may re-layout freely.** A chat request can move or resize anything, including elements
  the owner placed by hand. This is acceptable because every AI revision is one undoable step
  (ADR 0004), so a misplaced layout can be reverted in one action.
- **Drag aids in v1:** snapping with alignment guides, arrow-key nudging and a safe-margin warning
  (see Requirements).
- **Every completed drag, resize or nudge is one undoable step** in the template's history, covered
  by undo and redo (ADR 0004).
- **Settled in [ADR 0006](../adrs/0006-template-builder-drag-and-resize.md):**
  - A text element that has been resized is in **fixed-size** mode: the controls show one font
    size, and the owner can switch it back to shrink-to-fit.
  - Snap distance, nudge steps, minimum sizes and the safe margin are global values the owner can
    edit on the settings screen.
  - Template redo and the 100-revision history limit from ADR 0004 are built in this task.
- **Warn, never block,** consistent with the rest of the builder: safe-margin and overlap warnings do
  not stop the owner from saving.

## Flow

1. The owner opens a template in Template Builder (new, from a reference, from a prompt, or an
   existing one). The preview shows it as today.
2. The owner clicks an element on the preview. It is selected, with handles around it.
3. The owner drags it to a new place, or drags a handle to resize it. Guides appear while dragging
   and the element snaps to them.
4. The controls beside the preview show the new values. The owner can also type or slide the
   values, and the element moves.
5. The owner can nudge the selected element with the arrow keys, and undo or redo any step.
6. The owner saves. The stress test runs as today, using the resized boxes.

## Requirements

**Selecting and moving**

- Clicking an element selects it; clicking empty canvas deselects it. One element is selected at a
  time.
- A selected element can be dragged anywhere on the 1080 × 1350 canvas.
- Elements hidden through "show or hide optional elements" are not on the canvas and cannot be
  dragged until shown again.

**Resizing**

- Handles on the edges and corners of the selected element.
- **Text elements:** edge handles resize the box (text wraps); corner handles scale font size with
  the box. The font size is shown in the controls and stays within the template's allowed range.
- **Product image and logo:** all handles resize proportionally; the aspect ratio is kept.
- Minimum sizes apply so an element cannot be dragged down to nothing.

**Drag aids**

- **Snap and guides:** while dragging or resizing, the element snaps to the canvas edges, the canvas
  centre, and the edges and centres of other elements. A guide line shows what it snapped to.
- **Arrow-key nudging:** with an element selected, the arrow keys move it by a small step; with the
  shift key, by a larger step. Holding down the key does not flood the history: one run of nudges is
  one undo step.
- **Safe-margin warning:** an element outside the safe margin of the canvas, or overlapping another
  element, shows a warning on the element and in the builder. Warnings never block saving.
  Intentional overlaps (e.g. text over the product photo) are allowed; the warning is only
  information.

**Sync with controls and AI**

- Dragging updates the matching controls live; changing a control moves the element on the preview.
- After an AI chat revision, the preview and controls show the AI's positions and sizes, and the
  revision is one undo step.
- Undo and redo cover drag, resize, nudge, control changes and AI revisions in the same history.

**Saving and generating**

- Saved positions and sizes are part of the template and apply on the Generate page and in the
  generated image exactly as shown in the builder preview.
- Existing templates open with their current layout; nothing moves until the owner moves it.
- The existing colour-theme presets, sample content and text-length stress test keep working with
  dragged layouts.

## Out of scope

- Clicking an element and giving the AI an instruction scoped to it (parked: drag fixes the failure
  more directly).
- Dragging or editing styles on the Generate page; one-off per-creative layout tweaks (parked).
- Brand-specific template copies (Task 4) and image cleanup (Task 5).
- Applying layout suggestions from the Generate critique (parked).
- Adding new kinds of element, layers, grouping, rotation, or free-form shapes.
- Multi-select and moving several elements at once.
- Touch and mobile editing.
- Other output sizes (portrait 1080 × 1350 only).

## Acceptance criteria

- The owner can select any element in the preview and drag it to a new position, and the controls
  show the new position.
- Edge handles on a text element change its box and the text re-wraps with the font size unchanged;
  corner handles change the font size with the box.
- Resizing the product image or logo keeps its aspect ratio.
- Dragging snaps to canvas edges, canvas centre and other elements, and a guide line shows the
  snap.
- Arrow keys nudge the selected element; shift+arrow moves it by a larger step; a run of nudges is
  one undo step.
- An element outside the safe margin, or overlapping another, shows a warning; saving is still
  possible.
- Changing a control moves the element on the preview, and dragging changes the control; they never
  disagree.
- An AI chat revision that moves elements can be undone in one step, and the elements return to
  where they were.
- Undo and redo reverse and reapply drags, resizes, nudges and AI revisions, and still work after a
  page reload (ADR 0004).
- A text box resized too small for its text fails the stress test, and the owner can still choose
  save anyway.
- A saved template generates an image with every element in the same place and size as the builder
  preview.
- Templates saved before this change open unchanged and still generate as before.

## Success looks like

- Position and size are fixed by dragging, without chat rounds. The AI chat is used for style and
  mood.
- Fewer rounds of AI chat per template than today.
- The owner stops saying "the AI didn't do what I meant" about layout.

## Open questions for architecture

- How are positions and sizes stored in a template today, and does dragging need a different layout
  model (e.g. absolute coordinates) from the current presets? How do existing templates map onto
  it?
- How does the builder preview turn pointer movements into layout changes while keeping the
  preview identical to the generated image?
- How do history steps work for rapid, continuous actions (a drag, a run of nudges), and how does
  ADR 0004's history model apply?
- How is the AI revision told about the current layout, and how does the AI's output stay
  consistent with the same position and size values the controls use?
- What are sensible defaults for the snap distance, nudge steps, minimum element sizes and the safe
  margin?
- Does the builder page's current structure hold selection, handles, guides and live control sync,
  or does it need a different front-end approach?
- How does text-box resizing interact with the stress test and with per-field maximum text length?
