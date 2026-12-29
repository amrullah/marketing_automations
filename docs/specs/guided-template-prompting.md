# Spec: Guided Template Prompting

Status: Built · Date: 2026-12-28 · Follows: [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) (Task 3) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md), [template-model-choice.md](template-model-choice.md) and [reference-library.md](reference-library.md) · Input: [sample prompt analysis](../research/2026-12-28-sample-prompt-analysis.md) · Architecture: [ADR 0013](../adrs/0013-guided-template-prompting.md) · Changed by: [2026-12-29-visual-examples-for-guided-inputs](../improvements/2026-12-29-visual-examples-for-guided-inputs.md)

## Why

A template starts from a blank text box, and the owner doesn't know what to ask for. Prompts borrowed from
image generators don't fit: they describe a photo, while the builder draws a layout in brand colours. Some of
their wording leads to poor drafts.

References already carry tags, but the tags have no effect on the draft made from them.

Goals:

- Help a non-expert describe a design by choosing, not by writing.
- Make use of reference tags, and let the owner take them out if they don't help.
- Make it easy to change something, retry and compare with the earlier drafts.
- Warn about wording that is known to give poor results.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser, each time they start a
template from a reference or a text prompt (3–5 times a week). Clients never use it.

## Key decisions

- **Seven optional guided inputs plus a free-text box.** Each input defaults to **Let the AI decide**, so the
  form can be used without touching any of them.
- **The style decides the content; the inputs decide the look and layout.** No input can remove a field.
- **What the owner chooses wins.** A chosen input overrides the free text, the tags and the reference image.
  Inputs left on **Let the AI decide** follow the reference, if there is one.
- **A tag that matches an option pre-selects it. Any other tag is its own chip**, sent as a theme hint. Both
  can be removed. No AI call is used to interpret tags.
- **Poor wording is pointed out, not changed.** The owner accepts a suggested fix or ignores it. It never
  blocks sending.
- **The built request can be read but not edited.** Changes are made through the inputs.
- **Every retry adds a round of drafts, and all rounds stay until the first save.** Any draft from any round can
  be kept.
- **The owner always chooses the draft to keep**, even when only one model was asked.
- **A fixed tone swaps the brand's background and text colours** when the brand has the opposite tone. It can be
  changed later in the editor.
- **Three new rules for the AI apply to every first draft**, with or without guided inputs.
- **Usage is recorded, not shown.** There is no new summary screen.

## Guided inputs

One option can be chosen per input. "Let the AI decide" is always available and is the default.

| Input | Options |
|---|---|
| Mood | Calm, opulent, moody, futuristic, warm, industrial, playful, energetic |
| Look | Minimal, editorial, geometric, 3D-like |
| Background | Plain, gradient, glass panels, soft folds, brushed metal, podium or stage, abstract landscape |
| Light | Even, soft glow, side light, spotlight, light streak |
| Tone | Follow the brand, always light, always dark |
| Main focus | Product, offer, headline, quote |
| Text placement | Top, centre, bottom, left, right |

- **Look** is the analysis's "visual style". It has a different name so it isn't confused with the template
  **style**, which decides the content.
- **Main focus** offers only what the chosen style contains. "Quote", for example, is offered only for Social
  proof.
- Background offers only what the builder can draw, not photographic scenes.

## Flow

**First round**

1. The owner chooses a starting point and a style, as today. The form shows what the style always includes, for
   example "Product image, offer, promo code, CTA".
2. When starting from a reference, its tags appear: matching ones as pre-selected options, the rest as chips.
3. The owner sets any inputs they want, removes tags they don't want, and optionally adds free text.
4. Wording that tends to give poor results is highlighted, with a reason and a suggested fix.
5. They can open **See what the AI is asked** to read the request.
6. They choose one to three models and ask for the draft, as today.

**Another round**

1. The owner doesn't like the drafts. The form still holds everything they entered.
2. They remove a tag, or change an input, the free text or the models, and ask again.
3. The new drafts appear next to the earlier ones, labelled with what changed, for example "Removed: leather ·
   Light: spotlight".
4. They keep any draft from any round. The others stay available until the template is saved.

The form stays beside the rounds, so the owner can change it while looking at the drafts.

## Requirements

**Guided inputs**

- Available when starting from a reference image or a text prompt. Duplicating a template asks for no first
  draft, so it shows no inputs.
- Each option has a plain-language label, with a short explanation where the meaning isn't obvious.
- A text-prompt start needs at least one chosen input or some free text. A reference start needs neither.
- If the owner changes the style and the chosen main focus no longer applies, it returns to **Let the AI decide**
  and the form says so.

**Tone**

- **Always dark** and **Always light** hold for every brand the template is used with. A brand that already has that
  tone looks the same as before.
- If the tone is left on **Let the AI decide**, the AI may choose one, for example from a dark reference.
- After a draft is kept, the tone can be changed with a control in the editor at no cost, or through the chat.
- Existing templates follow the brand, as today.

**Reference tags**

- Matching ignores upper and lower case and surrounding spaces.
- A pre-selected option shows that it came from the reference. Removing it returns the input to **Let the AI
  decide**.
- If two tags match the same input, the first in alphabetical order is pre-selected and the other becomes a chip.
- A tag never replaces an input the owner has already set. It becomes a chip instead.
- A removed tag stays visible as removed and can be put back.
- Removing a tag affects only this template. The reference keeps its tags.
- Choosing another reference replaces the tags and keeps the inputs the owner set.
- A reference without tags works as today.

**Free-text check**

- Runs while the owner writes, without an AI call and without cost.
- Covers at least:

| Wording | Example | Suggested fix |
|---|---|---|
| Camera and render terms | "85mm lens", "8k", "octane" | Remove; it has no effect on a layout |
| Absence of content | "no text", "no logos", "no objects" | Remove; the style decides the content |
| Named colours | "deep emerald" | Remove; the brand kit decides the colours |
| Real places | "luxury terrace" | Use an abstract background |
| Fixed empty areas | "empty left third" | Use **Text placement** instead |

- Each finding can be fixed with one click or dismissed. A dismissed finding doesn't return for the same
  wording in this brief.
- A fix that sets an input never replaces an input the owner has already set without asking.

**The request**

- Has the same three sections in the same order for every model: content, layout and look.
- The read-only view shows exactly what is sent for this brief, and updates as the inputs change. The general
  instructions sent with every request are not shown.
- An input left on **Let the AI decide** is left out of the request rather than filled with a default.

**Rules for the AI, on every first draft**

- The product slot is only for the product, never for a background picture.
- The text colour is never used as a large background, because on a dark brand it is light.
- Real places are turned into abstract shapes.

These add to the existing rule that the style's fields are always included and visible.

**Rounds**

- There is no limit on rounds. The total cost of the template, including every round, is visible, as today.
- Each round has one to three models, chosen again or left as they were.
- Retrying a failed draft, or adding a model, stays in the same round and sends the same request. A round has at most
  three running or successful drafts.
- Each draft shows its round, model, effort, cost and what changed since the round before.
- Starting a round doesn't cancel or remove earlier drafts, including any still running.
- The owner can use an earlier draft's inputs as the starting point for the next round.
- Changing the starting point, reference or style after the first round starts a new brief.
- Unsaved rounds and the current inputs survive closing and reopening the builder. Inputs that were not sent yet are
  kept only in the browser they were entered in.
- If every draft in a round fails, the inputs are kept and earlier rounds are not affected.
- After the first save, the drafts that were not kept are dropped, as today. Further changes go through the
  controls and the chat.

**Model results**

- Only drafts from the same round are compared, because other rounds had a different request. When the template is
  saved, the comparison that counts is the round the kept draft came from.

**Recording**

- For every draft: its round, inputs, tags used, tags removed, free text, and whether it was kept.
- This stays after drafts are dropped at the first save, so that these can be answered later: how many rounds a
  template needs, which inputs are used, and which tags are removed before a draft is kept.

## Out of scope

- Checks on the rendered draft, such as a covered product, text that is too small, or contrast measured on
  gradients and glass. These protect every draft and belong in a separate improvement.
- Guided inputs for chat changes or **Suggest improvements**.
- Editing the built request directly.
- Interpreting tags or free text with AI.
- Changing free text without the owner's action.
- Choosing several options for one input, adding own options, or saving a set of inputs for reuse.
- Other parameters from the analysis: product size, text treatment, type character, brand colour strength,
  density and shape language.
- Searching references by tag, beyond the filter that exists today.
- A screen that summarises input and tag usage.
- Picture generation.

## Acceptance criteria

- A draft can be requested from a text prompt with only guided inputs and no free text.
- A draft can be requested from a reference without touching any input or tag.
- With every input on **Let the AI decide**, the request contains no guided input.
- A reference tagged "calm" and "leather" pre-selects the mood "Calm" and shows "leather" as a chip.
- Removing "leather" leaves it out of the next request, and the reference still has the tag. It can be put back.
- A chosen input is stated in the request as taking priority over the reference image.
- "Quote" can be chosen as main focus for Social proof but not for Offer / sale.
- "85mm lens, no text" in the free text gives two findings. Accepting a fix changes the text, ignoring both still
  allows sending.
- **See what the AI is asked** matches the request that is sent.
- After a second round, the drafts of both rounds are shown, the new ones say what changed, and a draft from the
  first round can be kept.
- Rounds and inputs are still there after closing and reopening the builder before the first save.
- A brief with one model shows its draft beside the form and keeps nothing until the owner chooses.
- A template set to always dark has a dark background with a light brand and with a dark brand, and changing the tone in
  the editor makes no AI call.
- After saving, the drafts that were not kept are gone, and the inputs and tags of every round are still recorded.
- With two rounds, the model results count only the round of the kept draft.
- The three new rules are part of every first-draft request, and are not applied to chat changes.
- Existing templates open and generate as before.
- Calls to real models cost money and are tested only with the owner's permission.

**Live check, only with the owner's permission:** run the terrace, velvet and desert briefs from the analysis
again, built from guided inputs, and compare them with the stored drafts.

## Success looks like

- A non-technical user gets a draft worth refining without writing a prompt.
- Most templates need one or two rounds before a draft is kept.
- The product slot is no longer used for backgrounds, and designs keep their mood on light and dark brands.

## Open questions for architecture

Answered in [ADR 0013](../adrs/0013-guided-template-prompting.md).
