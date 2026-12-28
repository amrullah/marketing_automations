# Spec: Model Choice for Template Layouts

Status: Built · Date: 2026-12-28 · Follows: [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) (Task 2) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md) and [model-catalogue-and-price-updates.md](model-catalogue-and-price-updates.md) · Architecture: [ADR 0012](../adrs/0012-template-model-choice.md) · Changed by: [complete-first-drafts](../improvements/2026-12-28-complete-first-drafts.md)

## Why

Every template design comes from whichever model is set for that AI feature. The owner expects that other
models, including DeepSeek and OpenAI ones, will design better layouts for some briefs, but has no way to
try them while making a template.

Goals:

- Better template designs.
- Compare models on the same brief and keep the best draft.
- Show what each choice costs.
- Learn over time which models are worth using.

Whether other models really design better layouts is untested. This task is also how the owner finds out.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser, whenever they create or
refine a template. Clients never use it.

## Key decisions

- **Each AI action has its own model and effort level**: the first draft, chat changes and **Suggest
  improvements**. Choosing an expensive model for one does not change the others, so a strong model can
  draft and a cheaper one can make the small changes.
- **Both model and effort are chosen**, pre-filled from that action's Settings default.
- **Each choice is remembered with the template** and can be changed at any time.
- **The first draft can be requested from up to three choices at once**, shown side by side. Chat changes
  and improvements use one model only.
- **Drafts that were not kept stay available until the template is saved**, then are dropped. One brief
  produces at most one template.
- **A model that cannot do what a request needs is not offered.** A model that cannot read images is not
  offered for a start from a reference image.
- **A failed request is never passed to another model automatically.** The owner sees the error and decides.
- **Cost is shown as listed prices before and actual cost after.** There is no estimate before sending.
- **The tool records which drafts were kept**, so the owner can judge whether model choice is worth it.
- **Layouts only.** Models that generate pictures are not part of this.

## Flow

**Creating a template**

1. The owner chooses a starting point and style, as today.
2. They choose one to three models, each with an effort level. One is pre-selected from the Settings default
   for the first draft.
3. They ask for the draft. With more than one choice, the drafts appear side by side, each labelled with its
   model, effort and cost.
4. They keep one. It becomes the template's design. Chat changes and **Suggest improvements** keep their own
   choices and do not take over the draft's model.
5. Before saving, they can go back to the other drafts and keep a different one.

**Refining**

1. The builder shows a model and effort beside the chat and beside **Suggest improvements**, each set
   separately.
2. The owner changes either if they wish. The next request from that action uses the new choice, working
   from the design as it is now.

## Requirements

**Choosing**

- Offers every switched-on model in the catalogue whose provider has a key and which can do what the action
  needs. A model added later appears without any other change.
- Models that cannot be chosen are shown with the reason.
- Each model is shown with its provider and its listed price. Prices marked "up to" are shown that way.
- Only effort levels the model supports are offered.
- DeepSeek and OpenAI models, locked until now, can be chosen, both on a template and as Settings defaults
  for any AI feature whose needs they meet.

**Side-by-side drafts**

- Available when starting from a reference image or a text prompt. Duplicating an existing template asks no
  model for a draft, and takes over that template's choices.
- One to three choices. The same model can be chosen twice with different effort levels.
- All drafts are previewed with the same sample content and colour palette, so only the design differs.
- A slow or failed choice does not hide or delay the drafts that are ready.
- Drafts not yet saved survive closing and reopening the builder. A brief with no kept draft is listed as
  unfinished and can be discarded.
- A failed draft can be retried, with the same or another model, until the first save.
- Going back to another draft after making changes loses nothing: the changed design is still in history.

**Choices and defaults**

- The first draft, chat changes and **Suggest improvements** each have their own Settings default.
- The template remembers the choice for each action and shows it when reopened. A changed choice is
  remembered when it is next used.
- Accepting an improvement suggestion uses the choice for chat changes.
- Duplicates and brand copies keep the choices. An exported and imported template starts with the Settings
  defaults.
- A template made before this change starts with the Settings defaults.
- If a remembered model can no longer be used (switched off, or key removed), the builder says so, selects
  that action's Settings default and lets the owner change it before anything is sent.

**Cost**

- Each AI action shows what it cost afterwards, including failed requests that were charged.
- The builder shows the total AI cost of the template so far, including drafts that were not kept.

**Model results**

- A summary shows, for each model and effort level: how often it was in a side-by-side comparison, how often
  its draft was kept, and the average cost and waiting time of a draft.
- A comparison counts once the template is saved, with the draft that was kept at the first save. It needs at
  least two successful drafts. A single draft with no comparison is not counted as a win.
- Comparison counts and averages use successful drafts only. Failed drafts are counted separately.
- The summary can be read on screen. It does not change any default by itself.

**Problems**

- If a model fails, refuses or returns a design the tool cannot use, the message names the model and says why.
  The current design is unchanged, and the owner can retry or switch.
- If every side-by-side draft fails, the brief and reference image are kept so they need not be entered again.
- Designs from every model follow the same rules as today: the same fixed content fields, and the same
  stress test and contrast check.

- A request that gets no answer within 10 minutes fails and is not sent again automatically.
- A server restart fails the drafts that were running, and they can be retried.

## Out of scope

- Picture generation, including Nano Banana.
- Side-by-side results for chat changes or improvement suggestions.
- Saving more than one draft from a brief as separate templates.
- Estimating cost before sending.
- Choosing a model outside the Template Builder, other than the Settings defaults.
- Automatic fallback to another model after a failure.
- Automatically recommending or selecting the best model.
- Guided inputs such as mood and style, and comparing drafts after changing them (Task 3).

## Acceptance criteria

- A template draft can be made with a Claude, a DeepSeek and an OpenAI model, and each result can be edited
  in the builder like any other.
- Choosing three models gives three labelled drafts from the same brief, each with its cost.
- If one of the three fails, the other two are shown and the failure is explained.
- Another draft can be picked before saving. After saving, the others are gone.
- After a draft is made with an expensive model, chat changes and **Suggest improvements** still use their
  own choices.
- Changing the model for one action does not change the others, and keeps the design and its history.
- Each action's choice is still there after reopening the template.
- When starting from a reference image, a model that cannot read images cannot be chosen, and the reason is
  shown.
- The total AI cost of a template equals the sum of its logged calls.
- After saving a compared template, the summary counts the kept draft for the right model and effort.
- A model added on the models screen can be chosen on a template without any other change.
- Existing templates open and generate as before.
- Calls to real models cost money and are tested only with the owner's permission.

## Success looks like

- After a few weeks of use, the summary shows which models' drafts the owner keeps, and the Settings default
  for the first draft is set with that in mind.
- A non-technical user can make a template without touching the model choice.

## Open questions for architecture

Answered in [ADR 0012](../adrs/0012-template-model-choice.md).
