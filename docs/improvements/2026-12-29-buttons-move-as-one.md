# Improvement: Buttons and Badges Move as One

Status: Built · Date: 2026-12-29 · Improves: [template-builder-drag-and-resize.md](../specs/template-builder-drag-and-resize.md), [template-builder-and-brand-kit.md](../specs/template-builder-and-brand-kit.md) · Brainstorm: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 2) · Architecture: no new ADR; adds a layout rule to the template prompt

## Problem

In some templates, dragging a button or badge moves only its text. The fill, shadow and label stay
behind. In `fa79ca3e5358` (Industrial Offer Banner) the CTA moves as a whole, but the promo code does
not.

## Findings

- **Only the `data-slot` element can be dragged.** Offsets, compiled CSS and drag boxes all target it
  ([ADR 0006](../adrs/0006-template-builder-drag-and-resize.md) #1).
- **The two buttons are built differently.** `.cta` is the slot itself. `promo_code` is a child of
  `.promo-badge`, which holds the fill, the shadow and a "CODE" label.
- **Nothing tells the model which to build.** A text slot cannot have children, so a labelled badge
  gets a wrapper. The prompt and the validator accept either structure
  ([prompts.py](../../src/marketing_automations/ai/prompts.py)).
- **It is common.** In the stored templates, 38 of 95 text slots (17 of 26 templates) sit inside a
  wrapper that has its own background, border or shadow. 21 of those wrappers hold one slot and 17
  are panels shared by several. Decoration *beside* a slot is not counted.
- **A slot can carry its own label.** A `::before` label on the slot passes the contract, and the slot
  still shrinks its text to fit (checked by local rendering, no AI calls).

**Cause (confirmed):** decoration placed outside the slot is not part of the draggable element.

## Decisions

- **Fix it in the prompt only.** The drag behaviour does not change.
- **A button or badge is the slot itself**, so its fill, border, shadow and label move and resize
  with it.

## Options considered

| Option | Effort | Verdict |
|---|---|---|
| A: drag the wrapper that holds only that slot | M | Rejected by the owner for now |
| **B: prompt rule** | S | **Chosen** |
| C: group dragging for shared panels | L | Rejected for now. A new feature, deferred by ADR 0006 |

## Tasks

### 1. Prompt rule (S)

The system prompt says how to build a decorated text element. It applies to first drafts and to
elements added or re-laid out by a chat change. It does not make the model rebuild elements the owner
did not ask about.

Starting point for the wording:

> A button, badge, pill or plate is the text slot itself: put its fill, border, shadow and padding on
> the data-slot element, never on a wrapper. Draw a fixed label ("CODE") or ornament with ::before or
> ::after on the slot, inside its box, because the tool clips anything outside it. Size the slot to
> hold the label and the longest text.

A panel that groups several slots is still allowed. Moving one of its texts leaves the panel where it
is.

**Added during the build (approved by the owner):** the rule also says never to use `transform` on a
text slot. Dragging replaces a slot's `transform`
([ADR 0006](../adrs/0006-template-builder-drag-and-resize.md) #1), so a tilted badge would straighten
on its first drag. New drafts should therefore have no tilted badges.

## Out of scope

- Changing existing templates. Fix one by asking its chat, for example: "Rebuild the promo code badge
  so the badge and its CODE label are part of the promo code text element."
- A validator check for wrappers. It cannot tell a button from a shared panel reliably.
- Decoration that needs its own elements, such as inline SVG icons.

## Acceptance criteria

- **AC1**: The template system prompt contains the rule, including that the fill goes on the slot and
  that labels use `::before` or `::after`.
- **AC2**: A design whose promo code slot has its own fill and a `::before` label passes the contract.
- **AC3**: In the builder preview, dragging that slot moves the fill and label with the text.
- **AC4**: A long promo code in that slot still shrinks to fit.

**Live check, only with the owner's permission:** make a new offer draft with a promo code and drag
each button.

## Parked

- **Dragging the wrapper (option A).** Worth revisiting if models keep using wrappers, since it also
  covers existing templates.
- **Shared panels.** Needs group dragging.

## Things to watch

- How often new drafts still wrap a button. A prompt rule can be ignored.
- Whether `::before` labels look as good as separate label elements. They share the slot's font
  settings unless the CSS overrides them.
