# ADR 0011: AI Model Catalogue — Providers, Models and Prices in One Place

- Status: Accepted
- Date: 2026-12-28
- Related spec: [model-catalogue-and-price-updates](../specs/model-catalogue-and-price-updates.md) (task 1).
  Task 2 (model choice for template layouts) of the
  [2026-12-27 brainstorm](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) builds on it
- Amended: 2026-12-28, before acceptance, to answer the spec's open questions (#9, #10, #11, and details in
  #1 to #8)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#9 AI integration, #10 costs),
  [ADR 0003](0003-brand-kit-extraction-architecture.md) (#6 font suggestions),
  [ADR 0005](0005-generate-page-preview-and-critique.md) (#3 `app_settings`, #4 AI review)

## Context

The next two tasks need several AI providers (Claude, DeepSeek, OpenAI) and prices that are kept up to
date with the owner's approval. Today only Claude is supported, and what we know about a model is spread
over three places:

- `ai/config.py`: model, effort and fallback per feature.
- `prices.toml`: one price per model, tracked in git and read once at startup.
- `ai/backend.py`: how Claude is called.

There is no concept of a provider, and nothing records what a model can do.

### What we found
Checked on 2026-12-28:

- **Price lists:** LiteLLM and models.dev publish free, machine-readable prices for all three providers.
  They agree on the current Claude models we compared. LiteLLM also has the 1-hour cache-write price and
  a link to the provider's own page.
- **DeepSeek has two prices.** Its [pricing page](https://api-docs.deepseek.com/quick_start/pricing)
  charges twice the off-peak rate at peak hours. LiteLLM lists the peak rate, models.dev the off-peak one.
- **DeepSeek guarantees valid JSON, not our structure.** Its
  [JSON mode](https://api-docs.deepseek.com/guides/json_mode) does not enforce a schema, although
  models.dev says it supports structured output.
- **"DeepSeek V4.1 Flash" is called `deepseek-flash` in the API.** The version behind that name changes.
- **Existing bug:** if the API reports a model name without a price, `ai/priced.py` raises an error after
  the call is paid for and before it is logged.
- **The lists contain many entries we do not want.** LiteLLM has 139 OpenAI chat and responses entries,
  including dated copies, fine-tunes and audio models. Only 35 undated text models are in both lists.
- **Names differ between lists.** LiteLLM lists DeepSeek models with and without a `deepseek/` prefix, and
  calls Moonshot `moonshot` where models.dev uses `moonshotai`.
- **LiteLLM marks off-peak prices** in the field `off_peak_pricing`, so a peak rate can be recognised from data.
- **Mainstream OpenAI models work with Chat Completions.** The "pro", codex and some special-purpose models
  need the Responses API.

### Product decisions settled while drafting this ADR
- Providers and models are added and edited in the UI. This adds screens to task 1, and its spec must
  cover them.
- The default model and effort of every AI feature move to the Settings page.
- The connection for DeepSeek and OpenAI is built in task 1, but features cannot use it until task 2 (#10).
  The spec had placed all of it in task 2 and has been updated.

### Kept from earlier ADRs
- Every call stores a snapshot of the prices used, and a model without a price is refused (0002 #10).
- The UI does not write to files tracked in git (0005 #3).

## Decisions

### 1. The catalogue lives in the database and is edited in the UI

We decided to store providers and models in two new tables, `ai_providers` and `ai_models`, owned by a new
package, `catalogue`.

- **Provider:** ID, label, API format (`anthropic` or `openai`), address, name of the key variable, on or off.
- **Model:** the name sent to the API, provider, label, capabilities (decision 6), fallback (decision 7),
  accepted names (decision 8), on or off.
- **The provider's ID is its name in the price lists.** It must equal the LiteLLM name, and the same name is
  tried in models.dev. A repeated prefix such as `deepseek/` is removed from model names.
- **API keys stay in `.env`.** The table holds only the variable's name, and the UI shows whether that key
  is set. A new key needs a restart.
- Addresses must use `https`, because the key is sent there.
- Providers and models are switched off, never deleted, so old costs stay readable. A model that is a
  feature default cannot be switched off, and neither can its provider.
- On first start, the tables are filled with the three providers and the four Claude models in use today.

- **Why:** The owner can add a model, or a provider with a known API format, without changing code.
- **Rejected:**
  - *A tracked `models.toml` (recommended):* needs a file edit and a restart. The owner preferred the UI.
  - *A Python module:* every new model is a code change.
  - *Models only in the UI:* less to build, but every new provider needs a code change.
  - *Separate name fields for each price list (recommended):* correct for every provider, but adds two fields
    to the form.
  - *Looking up only the three first providers:* every price of an added provider would be typed by hand.
- **Accepted risk:**
  - A wrong capability or address breaks calls to that model until it is corrected.
  - A provider with another name in models.dev, such as Moonshot, gets proposed prices but no comparison and no
    suggested models.

### 2. Approved prices are rows in the database, and `prices.toml` becomes seed data

We decided to store prices in a new table, `model_prices`. Each approval adds a row, and the newest row per
model is the current price. Rows are never changed or deleted.

- `prices.toml` is read only when the price table is empty. After that, editing it has no effect, and its
  header comment must say so.
- Prices are read for each call, so an approval applies at once.
- Each row records its source (`seed`, `litellm` or `manual`), the source link and the approval time.
- A new model is saved together with its first approved price.

- **Why:** One source of truth with a full history, and no restart.
- **Rejected:**
  - *`prices.toml` with overrides in the database:* two places to look for the current price.
  - *An untracked file in `data/`:* history and safe writing would have to be built by hand.

### 3. A price is flat, at the peak rate

We decided to keep today's five values per million tokens: input, output, 5-minute cache write, 1-hour
cache write and cache read. A category that a provider does not charge for is 0.

- If a price depends on the time of day, we store the peak rate and mark the price as one (#11). The UI shows
  such costs as "up to".
- Surcharges for very long prompts (from 100k tokens) are ignored, because our prompts should stay far below that.

- **Why:** The shape stays as it is, and DeepSeek costs are never understated.
- **Rejected:**
  - *An extra off-peak rate with hours:* needs time-zone rules and is still wrong on Chinese public
    holidays.
  - *General pricing rules:* the most code, for prompt sizes we should not reach.
- **Accepted risk:** DeepSeek costs can be shown at up to twice the real amount.

### 4. Prices come from LiteLLM and are compared with models.dev

We decided that "Check prices" downloads both lists. LiteLLM supplies the proposed price, and a different
price in models.dev is flagged.

- The result shows old price, new price, source link and any disagreement. No price is saved until the owner
  approves. The check itself saves only its date and new suggestions (#9).
- The approval sends back the values the owner saw, so a later change in the list cannot slip in.
- If models.dev cannot be reached, the check still works and says that prices were not compared. If LiteLLM
  cannot be reached, or does not list the model, the owner can enter a price by hand.
- The requests contain no information about the owner or clients.

- **Why:** A mistake in one list becomes visible, and LiteLLM matches the values we store.
- **Rejected:**
  - *LiteLLM only:* a mistake is noticed only if the owner opens the provider's page.
  - *An AI model reading the providers' pages:* costs money, breaks when pages change and can misread tables.
- **Accepted risk:** DeepSeek is always flagged, because the lists use different rates. If the models.dev price
  equals LiteLLM's off-peak price, the UI gives that as the reason.

### 5. One adapter per API format

We decided to have two adapters behind the existing `AIBackend` protocol: Anthropic and OpenAI. The
provider's `api_format` selects the adapter. DeepSeek uses the OpenAI format at its own address.

- The OpenAI adapter uses **Chat Completions**. Models that LiteLLM lists as `responses` are not suggested, and
  the new-model form refuses them with the reason.
- `openai` becomes a runtime dependency.
- Image blocks become provider-neutral. Today the callers build them in Anthropic's format. Each adapter
  converts them.
- Each adapter converts token counts to our five categories. The OpenAI format counts cached tokens as part
  of the input, so they must be subtracted to avoid charging twice.
- A missing key affects only its provider, and the message names the key variable.

- **Why:** Two adapters cover all three providers, and a compatible new one needs only a database entry.
- **Rejected:**
  - *The LiteLLM library:* a large dependency, and Claude's fallback and usage reporting would have to be
    proven again. We use only its price list.
  - *One adapter per provider:* every new provider needs code, which weakens decision 1.
  - *The Responses API for OpenAI:* covers every OpenAI text model, but DeepSeek documents its JSON mode for
    Chat Completions, so a third adapter would be needed.
  - *Choosing the API per model:* the most code and tests, and one more field to get wrong.
- **Accepted risk:** OpenAI's "pro" and codex models cannot be used.

### 6. Capabilities are recorded: adapt where safe, block where not

We decided that each model records image input, enforced output structure, effort levels and maximum output.

| Missing | What happens |
|---|---|
| Enforced structure | The structure is described in the prompt and the answer is checked. Broken JSON or a wrong structure uses the existing single retry |
| Image input | Blocked before sending: no draft from a reference image, and not available as default for features that need images |
| Requested effort level | Not offered in the UI |

- The output limit sent is the smaller of our own limit and the model's maximum.
- The new-model form is pre-filled from the price lists and the owner confirms it. The lists can be wrong,
  as with DeepSeek's structured output. Effort levels come from models.dev, which lists them per model.

- **Why:** DeepSeek can be used, and problems we can predict are stopped before they cost money.
- **Rejected:**
  - *Requiring every capability:* excludes DeepSeek.
  - *Recording nothing and trying:* failures appear only after waiting and possibly paying.
- **Accepted risk:** Models without enforced structure may need a second paid call more often.

### 7. Feature defaults move to the Settings page, and only Claude has a fallback

We decided to store the default model and effort for all five AI features in `app_settings`, under the key
`ai_features`.

- The values from `ai/config.py` and its environment variables apply until the owner first saves, as with
  the instant checks (0005 #3). After that, the saved values win.
- Model and effort are chosen together, because effort levels differ by model.
- The server checks each choice when it is saved: the model is switched on, unlocked (#10), has a provider key,
  can do what the feature needs, and supports the effort level.
- `template_suggest`, `creative_critique` and `brand_font_suggest` always send an image, so they need image
  input. `template_create` sends one only with a reference image, and `template_edit` never does.
- `ai` owns these settings and rules. `catalogue` must refuse to switch off a model in use without importing
  `ai`, so it is given a function that names the features using a model.
- The fallback becomes an optional field of the model, allowed only for providers in the Anthropic format.
  Anthropic applies it on its side if Claude refuses. A model with a fallback still needs prices for both.
- For other providers, a refusal is shown to the owner and no other model is tried.

- **Why:** Models are managed in one place, and the owner always gets the model they picked.
- **Rejected:**
  - *Keeping defaults in `ai/config.py` (recommended):* smaller, but changing a default means editing an
    environment variable.
  - *The app falling back to Claude for every provider:* can cost twice, and gives a Claude design when
    another model is being tried.

### 8. Unknown model names are logged, then the call fails

We decided that a reported model name counts as known if it is one of these:

- the name of a model in the catalogue;
- the requested name followed by a date, such as `gpt-5.5-2026-04-23` for `gpt-5.5`;
- one of the requested model's accepted names.

For any other name, the call is logged with the new status `unknown_model`. Its cost uses the requested
model's price and is marked in the new column `cost_estimated`. Then the call fails, with a message that names
the reported model and says how to accept it.

The Claude adapter must also pass on the model name in the answer when there is no per-step usage. Today it
assumes the requested model, which would hide an unexpected name.

- **Why:** No spend goes unlogged, and the owner learns at once when a provider serves something unexpected.
  The date rule stops normal version names from failing paid calls.
- **Rejected:**
  - *Keeping the draft with a marked estimate (recommended):* the owner preferred to correct the catalogue
    first.
  - *Listed names only:* each new dated version would fail a paid draft.
  - *A test call when a model is added:* drafts still fail when the provider changes the name later.
  - *Logging tokens without a cost:* totals would be too low.
- **Accepted risk:** An unexpected name throws away a draft that was paid for.

### 9. A check remembers which models it has seen

We decided to add a table, `listed_models`, with one row per provider and listed text model. Its state is
`seen`, `suggested` or `dismissed`. The date of the last successful check is stored in `app_settings`, under
the key `price_check`.

- **A model counts as a text model worth suggesting** if LiteLLM lists it as `chat`, models.dev lists text as
  its only output, and its name does not end in a date.
- **First check of a provider:** its models are saved as `seen`, and `ai_providers.baseline_at` is set.
  Nothing is suggested. The date is needed because a provider may have no matching models at first.
- **Later checks:** a model without a row is saved as `suggested`, unless it is already in the catalogue.
- A suggestion disappears when the model is added or dismissed. "Added" is not stored, because it follows from
  `ai_models`.
- **If models.dev cannot be reached,** the check still succeeds and its date is updated, but `listed_models`
  and `baseline_at` stay as they are. New models are then found by the next check that reaches both lists.
- **If LiteLLM cannot be reached,** the check fails and nothing is saved.

- **Why:** What is new is known exactly, and requiring both lists removes almost all noise.
- **Rejected:**
  - *Everything in one JSON setting:* no new table, but a growing value that is rewritten on every change.
  - *Comparing release dates with the last check:* the least to store, but misses models listed some days after
    their release.
  - *LiteLLM with our own name rules:* needs one list, but leaves 75 OpenAI entries and rules to maintain.
  - *LiteLLM's type alone:* suggests audio, search and dated variants, which the spec excludes.
- **Accepted risk:** A model that models.dev never lists is not suggested. The owner can still add it by hand.

### 10. Task 1 builds both adapters, and a lock in code keeps features on Claude

We decided to build and test the OpenAI adapter and the provider-neutral image blocks in task 1. Until task 2,
features can use only providers in the Anthropic format.

- One constant in `ai` lists the API formats that features may use. Task 2 unlocks the others by changing it.
- The server applies the lock when feature defaults are saved. The Settings page shows locked models with the
  reason.
- Normal tests use fake answers. One opt-in live test per provider (`pytest -m live`) makes small paid calls.
  It needs that provider's key and the owner's permission before each run.

- **Why:** The provider design is proven before task 2 depends on it, while daily work stays on Claude.
- **Rejected:**
  - *Building the adapter in task 2 (recommended):* a smaller task 1, but the design is proven only later.
  - *Only the image blocks in task 1:* changes working Claude calls without a benefit yet.
  - *Making the models usable at once (recommended after the first choice):* no lock is needed, but features
    could already run on models that are new to the tool.
  - *A switch in `.env`:* one more setting to document, test and later remove.
  - *A lock field on the provider:* needs a data migration to unlock and is useless afterwards.
  - *Tests with fake answers only:* model names, token counts and effort settings would stay unproven.
  - *A test button in the UI:* new scope and one more kind of cost to log.
- **Accepted risk:** Finished code is unused by features until task 2.

### 11. Cost labels are stored with each call and sent beside the cost

We decided that a price records whether it is a peak rate (`model_prices.peak_rate`), and that each call copies
this to `ai_calls.cost_up_to`. It sits next to `cost_estimated` (#8).

- `peak_rate` is set when LiteLLM has `off_peak_pricing` for the model. For a price typed by hand, the owner
  ticks a box.
- Every API field that holds a cost gets two yes/no fields beside it, `cost_up_to` and `cost_estimated`. A total
  is marked if any call in it is marked.
- Creative reviews save their cost inside the review result, so the two values are saved there too. Older
  reviews without them count as unmarked.
- Texts that say costs come from `prices.toml` are changed to name the models and prices screen.

- **Why:** Past costs keep the right label when a price changes, and existing pages and tests keep working.
- **Rejected:**
  - *A flag on the provider:* simpler, but changing it relabels all past costs.
  - *DeepSeek only, in code:* wrong as soon as another provider has off-peak prices or DeepSeek drops them.
  - *One cost object with its labels:* a cleaner shape, but every cost field, page and many tests change at once.
  - *Labels only in the cost overview:* single drafts and reviews would show peak-rate costs without "up to".

## Interface changes

### Endpoints

| Endpoint | Change | Purpose | Request → Response | Decision |
|---|---|---|---|---|
| `GET /models` | New | The models and prices page, linked from Settings | none → HTML | #1 |
| `GET /api/ai/catalogue` | New | List providers, models and current prices, whether each key is set, the last check date and open suggestions | none → `{providers, models, last_checked_at, suggestions}` | #1, #2, #9 |
| `POST /api/ai/providers` | New | Add a provider that uses a known API format | id, label, format, address, key variable name → provider | #1, #5 |
| `PUT /api/ai/providers/{id}` | New | Edit a provider or switch it off; refused if it serves a feature default | same fields, `enabled` → provider, or 409 | #1 |
| `GET /api/ai/models/lookup` | New | Pre-fill the new-model form from the price lists | `provider`, `name` → suggested capabilities and price, or the reason the model cannot be used | #4, #5, #6 |
| `POST /api/ai/models` | New | Add a model with its first approved price | model fields, price → model | #1, #2 |
| `PUT /api/ai/models/{id}` | New | Edit a model or switch it off; refused if it is a feature default. The ID may contain a slash | model fields, `enabled` → model, or 409 | #1, #6, #7 |
| `POST /api/ai/prices/check` | New | Fetch both lists and compare; saves the check date and new suggestions, but no prices | none → `{checked_at, compared, changes, not_found, suggestions}`; each change has old price, new price, source link and disagreement | #4, #9 |
| `POST /api/ai/prices` | New | Save the approved prices | list of `{model_id, prices, peak_rate, source, source_url}` → current prices | #2, #11 |
| `GET /api/ai/prices?model_id=` | New | List a model's earlier prices | `model_id` → prices with source and date | #2 |
| `POST /api/ai/suggestions/dismiss` | New | Hide a suggested model for good | `{provider_id, name}` → remaining suggestions | #9 |
| `GET /api/settings/ai-features` | New | Read the default model and effort per feature, and which models each can use | none → `{features, options}`; a blocked option has a reason | #7, #10 |
| `PUT /api/settings/ai-features` | New | Save them; refused if a choice breaks a rule in #7 or #10 | `{feature: {model, effort}}` → same, or 422 | #7, #10 |
| `GET /api/builder/meta`, `GET /api/brands/meta` | Changed | `ai_configured` now means that the default model's provider has a key. The builder and brand pages keep working | unchanged shape | #5, #7 |
| Builder, brand and creative routes that return a cost | Changed | Say whether a cost is an upper limit or an estimate. Current callers keep working | existing fields plus `cost_up_to` and `cost_estimated` | #8, #11 |

Choosing a model when creating a template changes `POST /api/builder/templates`. That belongs to task 2.

### Data schema

![Schema changes](diagrams/0011-schema.svg)

Migration `0008` adds the four tables, and `cost_estimated` and `cost_up_to` on `ai_calls`, which are `0` for
existing calls. `listed_models` has the primary key (`provider_id`, `name`). The app fills the provider, model
and price tables on first start (decisions 1 and 2).

### Package interactions

![Package interaction changes](diagrams/0011-packages.svg)

`catalogue` does not import `ai`, so no import cycle appears. `ai` now reads the feature settings from `storage`.

## Consequences

- **Positive:**
  - Providers, models, capabilities and prices are described in one place and can be changed in the UI.
  - Price changes take effect without a restart and keep their history.
  - The unlogged-cost bug is fixed.
  - Task 2 starts with a connection that is already proven for DeepSeek and OpenAI.
- **Negative:**
  - Task 1 grows: it needs screens for providers, models, prices and feature defaults, and the OpenAI adapter.
  - Proving the OpenAI adapter needs DeepSeek and OpenAI keys and a small amount of spend in task 1.
  - The catalogue is in the git-ignored database, so its changes no longer show in git. Losing `data/` loses
    added models and approved prices.
  - Two API formats must be maintained and tested.
  - Existing tests must change, which needs the owner's explicit approval first. The ones known to depend on
    `prices.toml`, the fallback or the fixed defaults are in `test_builder_service.py`,
    `test_builder_api.py`, `test_brands_api.py`, `test_creative_costs_and_settings.py`,
    `test_credentials_and_nav.py` and the shared `fakes.py`.
- **Deferred:**
  - Which models to offer, and choosing one per template (task 2 spec).
  - Letting features use DeepSeek and OpenAI (task 2).
  - The Responses API, and with it OpenAI's "pro" and codex models.
  - Automatic or scheduled price checks. Checks run only when the owner asks.
  - Picture generation models, which are priced per image.
  - The same model name at two providers. A name can belong to only one provider for now.

## Open points (all settled)

**Settled during build**

- **Reported model names** (live calls, 2026-12-28): DeepSeek reports `deepseek-flash` unchanged. OpenAI reports a dated
  name, `gpt-5.4-nano-2026-03-17` for `gpt-5.4-nano`. Endings like `-20260423` and `-0423` count as dates too.
- **Effort levels** are sent unchanged (`effort` for Claude, `reasoning_effort` for the OpenAI format), because the
  catalogue holds each model's own levels. A model without levels gets no effort setting.
- **Output limit:** OpenAI takes `max_completion_tokens`. DeepSeek and other providers take `max_tokens`.
- **Key in logs:** 3 characters are shown. They were logged with errors, not at startup.
- **Prompt sizes:** the largest of 52 logged calls used about 7,500 tokens.

**Details added to the decisions**

- #3: if LiteLLM lists no cache-read price, the input price is used, so a cost is never understated.
- #4: a disagreement on an unchanged price is shown too (`unchanged_disagreements` in the check's answer).
- #6: "enforced structure" is pre-filled only for Claude and OpenAI, because the lists are wrong for DeepSeek.
- #6: broken suggestions for a template (`template_suggest`) fail with a clear message, because that feature has no retry.
- #7: a model that is the fallback of a feature's model also counts as in use. A fallback must be from the same provider.
- #7: `MA_FALLBACK_OPUS` and `MA_FALLBACK_SONNET` are gone. The fallback is set on the model.
- #8: a dated name of the fallback model is known too, and uses the fallback's price.
- #11: beside `round_cost_micro_usd` the labels are `round_cost_up_to` and `round_cost_estimated`, and likewise for
  `total_cost` and `review_costs`.
