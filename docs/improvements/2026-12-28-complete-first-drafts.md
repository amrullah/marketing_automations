# Improvement: Complete First Drafts

Status: Built · Date: 2026-12-28 · Improves: [template-model-choice.md](../specs/template-model-choice.md), [template-builder-and-brand-kit.md](../specs/template-builder-and-brand-kit.md) · Brainstorm: [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) (Task 2) · Architecture: no new ADR; changes one rule of [ADR 0002](../adrs/0002-template-builder-architecture.md) #1 and builds on [ADR 0012](../adrs/0012-template-model-choice.md)

## Problem

Some AI first drafts arrive without parts of the ad that their style calls for, such as the product image,
headline or CTA. The owner finds out by eye, after paying for the draft. It has happened twice, both times
with OpenAI models.

| | Incident 1 | Incident 2 |
|---|---|---|
| Brief | `9afe8464c2a8`, Minimal product | `e68d6e9e5aa3`, Offer / sale |
| Incomplete draft | `b275b8943b1d`, GPT 6.3 Astra | `15de4a02a47e`, GPT 6.2 Sol |
| What was wrong | Headline, offer and CTA left out | Product image present, but switched off in the settings |
| Same brief, complete | Opus `6417f692528a`, DeepSeek V4 Pro `d12be2524e06` | Opus `b64503b60ce6`, DeepSeek V4 Pro `ef6173aaffa9` |

## Findings

- **In incident 2 the image slot was not missing.** The draft's settings contain `"hidden": ["product_image"]`,
  and its note says "the optional photo is off by default". The builder can switch it on, but only inside the
  collapsed **Optional elements** section.
- **Switching it on does not fix the design.** Rendered with the image on, the photo fills the whole canvas and
  covers the desert scene. The model never made a layout with a product in it.
- **Both briefs read like image-generator prompts**: "no text, no logos, clean empty center" and "vast negative
  space in the upper half… no people". The owner meant them as the background mood of a normal ad.
- **The system prompt does not say which wins**, the brief or the style. It lists each style's "typical fields"
  only ([prompts.py](../../src/marketing_automations/ai/prompts.py)).
- **Nothing checks for completeness.** A design passes with a single slot, and hidden fields are not looked at
  ([service.py](../../src/marketing_automations/builder/service.py)).
- **Every other saved AI template is complete**: 19 Claude first drafts and one from DeepSeek.

**Likely cause (not proven):** the GPT models followed the brief literally where the prompt left room for it.
The evidence is two briefs, with one draft from each GPT model.

## Decisions

- **The brief sets the look; the style sets the content.** A brief cannot remove a field.
- **Every first draft has all of its style's fields, switched on.** The owner can hide or remove any afterwards.
- **An incomplete draft is retried once automatically, then shown with a warning.** It is not failed, because
  the design is already paid for and may still be useful.
- **The tool guides the owner to the chat**, with a ready-made message, instead of adding elements itself.
- **Extra elements outside the style are added through the chat**, as today.

## Options considered

| Option | Effort | Verdict |
|---|---|---|
| A: prompt rule only | S | Rejected. Nothing catches a model that ignores the rule |
| **B: prompt rule, check with one retry, guided fix** | S–M | **Chosen** |
| C: B plus a check that brand colours are visible | M | Rejected for now. A separate problem, and its threshold needs tuning |

Ideas rejected along the way:

- **A button that adds the missing element.** A box placed on a finished layout lands on top of something. It
  needs position, size, layering and colours, for an image as much as for a headline or CTA. It also leaves the
  owner to repair each draft by hand.
- **The tool inserts a default box.** Same problem, without the owner asking for it.
- **Switching hidden fields on automatically.** Free, but in incident 2 it would have ruined the design.
- **Ticking the wanted fields for each brief.** Another control on the form for a rare need.
- **Letting the brief leave fields out.** The model would have to interpret the wording, which is what failed.

## Tasks

### 1. Prompt rule (S)

- The system prompt says that the brief describes the look, and that the style's fields are always included and
  switched on. Words such as "empty", "no text", "no logos" or "negative space" apply to the background art.
- "Typical fields" becomes "Required fields".
- The rule covers first drafts only. The same system prompt is used for chat changes and **Suggest
  improvements**, where the owner may ask to remove a field.

Starting point for the wording:

> For a first draft, the request describes the look and mood; the style decides the content. Include every
> required field of the style, visible, and compose the layout around them. If the request says "empty",
> "no text" or "no logos", apply that to the background art, never to the fields.

### 2. Check, retry and guide (S–M)

**Check and retry**

- A first draft is complete when every field of its style is in the design and none is hidden, either directly or
  through an optional element around it. The logo is not a style field and is not checked.
- An incomplete draft uses the existing single automatic retry. The retry names what is missing or hidden and
  asks for a layout that includes it.
- One retry covers both kinds of problem, rule violations and missing fields. There is never a third call.
- If the retry breaks the template rules, or does not answer, and the first answer was only incomplete, the
  first answer is used. If both are usable but incomplete, the one with fewer missing fields is used, and the
  retry wins a tie.
- A design that breaks the template rules is still rejected as today.

**Warn and guide**

- The draft card shows what is missing, for example "Missing: product image".
- The builder shows the same notice after the draft is kept. This matters most when one model was chosen,
  because that draft is kept automatically and its card is never seen.
- The notice offers a suggested chat message. **Use this message** fills the chat box and sends nothing, so the
  owner can edit it first.
- The notice covers only fields that were missing from the first draft and still are. It goes away once they are
  added, and never appears for a field the owner removed or hid later.
- **Dismiss** hides it for that template. It never blocks saving.

```
! This design has no product image. Ask the AI to add it:
  "Add a product image in the open space. Keep the background
   and make sure it doesn't cover any text."
  [Use this message]                              [Dismiss]
```

The missing fields can be worked out from the stored design, settings and style, so no database change is
expected.

## Cost

A retry is a second paid call, so it roughly doubles the cost and waiting time of an incomplete draft. In
incident 2, one call cost about $0.04 for GPT 6.2 Sol, $0.13 for Opus and $0.03 for DeepSeek V4 Pro. Complete
drafts cost the same as today.

## Out of scope

- Checking chat changes, accepted suggestions, duplicates, imports or brand copies for missing fields.
- Judging the layout, such as elements that overlap.
- Different rules for each model or provider.

## Acceptance criteria

- A first draft without its style's CTA triggers one retry, and the retry request names the CTA.
- A first draft with the product image hidden is treated the same way, including when an optional element around
  the image is what is hidden.
- A complete first draft makes one call.
- If the retry is complete, the draft has no warning.
- If the retry is still incomplete, the draft can be kept and its card names the missing fields.
- If the first answer is only incomplete and the retry breaks the template rules, the first answer is shown with
  its warning.
- No draft makes more than two calls, and its cost includes both.
- A single-model draft that is kept automatically shows the notice in the builder.
- **Use this message** fills the chat box without sending anything.
- The notice goes away when the field is added, and does not appear when the owner hides a field that the first
  draft had.
- Removing a field through the chat causes no retry and no notice.
- Existing complete templates open without a notice.

**Live check, only with the owner's permission:** run both incident briefs again on the GPT models that failed,
and compare the drafts with the originals.

## Parked

- **Brand colours that barely show.** Incident 1 also covered the brand background with a 97.5% opaque white
  layer, so changing the brand kit had almost no effect. Still unfixed; it deserves its own improvement.
- **A hint on the creation form** saying what the chosen style always includes. Fits better in the brainstorm's
  Task 3 (guided template prompting), which reworks that form.
- **Counting incomplete drafts per model** in the model results. Worth adding if warnings turn out to be common.

## Things to watch

- How often the retry runs, and for which models. If it is often, the prompt rule is not working.
- Whether suggested chat messages give a good layout, or owners make a new draft instead.
