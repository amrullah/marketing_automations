# Spec: Model Catalogue and Price Updates

Status: Built · Date: 2026-12-28 · Follows: [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) (Task 1) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md) · Architecture: [ADR 0011](../adrs/0011-ai-model-catalogue.md)

## Why

The tool works out the cost of every AI call from a price list that the owner keeps up to date by hand.
If a price is out of date, the costs shown are wrong. A model without a price is refused, so every new
model also needs someone to find its prices and type them into a file.

The next task lets the owner choose between Claude, DeepSeek and OpenAI models. Before that, adding a
model and keeping its price right has to be quick, and possible without editing files.

Goals:

- Find price changes without reading three providers' pricing pages.
- Keep the owner in control: no price changes without approval.
- Add a model or a provider from the UI.
- Choose which model each AI feature uses.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser. Prices change and models
are released only occasionally, so these screens are used rarely and must be clear without practice.
Clients never use them.

## Key decisions

- **Prices are found by the tool and approved by the owner.** Checks run only when the owner asks.
- **A proposed price is approved or skipped, never edited.** A price is typed by hand only when the price
  list cannot be reached or does not list the model. *(Accepted: if a listed price is wrong, the owner can
  only skip it, so the old price stays in use and the same proposal returns at the next check. A new model
  with a wrong listed price should not be added until the list is corrected.)*
- **The prices screen shows when prices were last checked**, and highlights it after 30 days. There are no
  reminders elsewhere in the tool.
- **A check also suggests newly released models** from the owner's providers: only ones that appeared
  since the previous check.
- **Past prices of a model can be seen on screen.**
- **DeepSeek and OpenAI models can be added and priced now, but features cannot use them until Task 2.** The
  connection to them is built and tested in this task. Until Task 2, only Claude-style models can be chosen for
  an AI feature. *(Changed while amending ADR 0011: the connection was planned for Task 2.)*
- **Models and providers are switched off, never deleted**, so old costs stay readable.
- **API keys are not entered in the UI.** The owner puts a key in the `.env` file and restarts the tool.
  The UI shows whether each provider's key is set.

## Flow

**Checking prices**

1. The owner opens the models and prices screen. It shows each model's current price and the date of the
   last check.
2. They press **Check prices**.
3. The tool shows what changed: old price, new price, a link to the source, and a warning where a second
   price list disagrees. It also shows any newly released models.
4. The owner approves the changes they accept and leaves the rest.
5. Approved prices apply to the next AI call. No restart is needed.

**Adding a model**

1. The owner starts from a suggested model, or enters a model name and provider.
2. The form is filled in from the price lists: what the model can do, and its price.
3. The owner checks it against the provider's page if they wish, and saves. The model and its first price
   are saved together.

**Choosing the model for a feature**

1. On the Settings page, the owner picks a model and effort level for each of the five AI features.
2. The next call for that feature uses the choice.

## Requirements

**Models and prices screen**

- Lists providers and their models, including switched-off ones, marked as such.
- Shows for each model its current price for each of the five kinds of tokens, its source (the original
  price file, the price list, or typed by hand) and the date it was approved.
- Shows each model's earlier prices, with date and source.
- Shows whether each provider's key is set, and the name of the key to add if it is not.
- Where a provider charges more at certain hours (DeepSeek), the higher price is used and costs are shown
  as "up to", everywhere the tool shows them. When typing such a price by hand, the owner ticks a box.
- On first use, the screen already has Claude, DeepSeek and OpenAI as providers, and the Claude models in
  use today with their current prices.

**Price check**

- Covers every switched-on model.
- A model whose price is unchanged needs no action. If nothing changed, the screen says so.
- Each change can be approved on its own, and all shown changes can be approved together.
- What is saved is exactly what the owner saw.
- A disagreement between the two lists is flagged, with a reason where known (DeepSeek's two time-of-day
  rates).
- A model that the price list no longer includes keeps its price, and the check says it was not found.
- Past AI calls and their costs never change.

**Suggested new models**

- Only text models from providers the owner has switched on. No image, audio or other kinds, and no dated
  copies of a model.
- Only models that appear in both price lists. If the second list cannot be reached, new models are suggested
  at the next check that reaches both.
- Only models that appeared in the price list since the previous successful check. The first check, and
  the first check after adding a provider, suggest nothing.
- A suggestion stays until the owner adds or dismisses it. A dismissed model is not suggested again, but
  can still be added by hand.

**Adding and editing**

- A provider can be added if it works like one of the two supported kinds (Claude-style or
  OpenAI-style). Its address must be secure (https).
- A provider is added under the name the price list uses for it. If the second list uses another name, its
  prices are not compared and none of its models are suggested.
- OpenAI models that need OpenAI's newer connection type ("pro" and codex models) cannot be added, and the form
  says why.
- A model records what it can do: read images, follow a set answer structure, effort levels, and maximum
  answer length. The form is pre-filled, and the owner can correct these.
- A model cannot be saved without a price.
- A Claude-style model can name another model to fall back to if it refuses. Both need prices.
- A model used by any feature cannot be switched off, and neither can its provider. The message names the
  features.

**Feature defaults**

- One model and effort level for each of the five AI features.
- Only models that can do what the feature needs are offered. For example, a feature that reads images
  does not offer a model that cannot.
- Only effort levels the chosen model supports are offered.
- Models that are still locked (DeepSeek and OpenAI, until Task 2), or whose provider has no key, cannot be
  chosen, and the reason is shown.
- Until the owner first saves, the features keep the models and effort levels they use today.

**Problems and edge cases**

- If the price list cannot be reached, the owner is told, and nothing changes. The date of the last check
  stays as it was.
- If only the second list cannot be reached, the check works and says the prices were not compared.
- If the price list does not include a model being added, the owner types the price by hand.
- If a provider answers with a model name the tool does not know, the call and its cost are still logged,
  marked as estimated. The call then fails with a message that names the model and says how to accept it.
  A dated version of the requested model's name counts as known.
- The price lists are public, and nothing about the owner or their clients is sent when reading them.

## Out of scope

- Using DeepSeek or OpenAI models for an AI feature (Task 2).
- OpenAI's "pro" and codex models.
- Choosing a model while creating a template (Task 2).
- Automatic or scheduled price checks.
- Editing a proposed price before approving it.
- Reminders outside the models and prices screen.
- Deleting models, providers or old prices.
- Entering API keys in the UI.
- Picture generation models.
- Different prices by time of day or prompt length.

## Acceptance criteria

- After **Check prices**, every changed price is shown with old value, new value and source link, and
  nothing is saved until approved.
- An approved price is used by the next AI call, without a restart. Earlier calls show the same costs as
  before.
- A skipped change leaves the old price in place.
- The screen shows the date of the last successful check, highlighted when more than 30 days old.
- A model released after the previous check is suggested, can be added from the suggestion, and does not
  return once dismissed.
- A new model can be added with its price without editing any file, including by hand when the price list
  does not include it.
- A new provider of a supported kind can be added from the UI, and the screen shows whether its key is set.
- A model's earlier prices can be seen with their dates and sources.
- On Settings, a Claude model and effort level can be chosen for each of the five features, and the next
  call uses it.
- A model used by a feature cannot be switched off.
- An unknown model name in an answer results in a logged cost marked as estimated, and a clear message.
- Existing costs, templates, brands and creatives are unaffected after the change.
- A small test call to DeepSeek and to OpenAI returns a valid answer and the right cost. These calls cost money
  and run only with the owner's permission.
- On Settings, DeepSeek and OpenAI models are shown as locked, with the reason.

## Success looks like

- Updating prices takes under two minutes, without opening a provider's pricing page unless a warning
  appears.
- Adding a newly released model takes under five minutes.
- The owner no longer edits a price file.

## Open questions for architecture

None. [ADR 0011](../adrs/0011-ai-model-catalogue.md) answers the earlier ones: suggested models and the
last-checked date (#9), and the order of work (#10).
