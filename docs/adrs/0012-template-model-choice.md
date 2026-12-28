# ADR 0012: Model Choice for Template Layouts

- Status: Accepted
- Date: 2026-12-28
- Related spec: [template-model-choice](../specs/template-model-choice.md) (task 2 of the
  [2026-12-27 brainstorm](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md))
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#8 templates and revisions, #9 AI rounds),
  [ADR 0004](0004-undo-and-edit-history.md) (#7 history), [ADR 0011](0011-ai-model-catalogue.md)
  (catalogue, adapters, feature defaults)

## Context

The owner wants to choose a model and effort level for each AI action on a template, and to compare up to
three first drafts side by side.

Much of this exists already:

- First draft, chat changes and **Suggest improvements** are separate AI features with their own Settings
  default (0011 #7).
- The OpenAI-format adapter for OpenAI and DeepSeek is built. A constant keeps features on Claude, and
  changing it unlocks them (0011 #10).
- Every round sends the whole design and the last chat messages, and keeps no provider state (0002 #9). A
  conversation therefore continues after switching provider.
- Models without enforced answer structure get it described in the prompt, checked and retried once
  (0011 #6).

What is missing:

- A call cannot override the model of its feature.
- A first draft exists only as a template, and the typed brief is not stored.
- All requests wait for their answer. There are no background jobs or polling.
- The call log records neither effort nor waiting time.
- No time limit is set, so the SDK defaults apply: 10 minutes and up to two automatic resends.
- No DeepSeek or OpenAI model has yet produced a template design here.

## Decisions

### 1. Briefs and unkept drafts have their own tables

We decided to store each brief in `template_draft_requests` and each model's attempt in
`template_draft_candidates`.

- The request reserves the template ID before any AI call. Calls are logged against it, so the template's
  total cost includes drafts that were not kept.
- The template row is created only when a draft is kept. Until then the brief is listed as unfinished in the
  builder, and can be reopened or discarded.
- Keeping a draft adds its design as a revision (source `ai_create`). Keeping another one before the first
  save adds a further revision on top of the head, so earlier changes stay in history.
- The first save clears the designs in the candidate rows. The rows themselves stay (decision 7).

- **Why:** Existing code can keep assuming that a template has a design.
- **Rejected:**
  - *Creating the template at once, with no design:* one list to show, but every screen and route must cope
    with an empty template.
  - *Drafts as template revisions:* reuses history, but a failed draft has no revision, and deleting the
    other drafts on save conflicts with the history rules.

### 2. First drafts run as server jobs, and the page polls

We decided that one request saves the brief, starts a background thread per chosen model and returns at once.
The page reads the status until no draft is running.

- A single first draft uses the same path. If it succeeds, it is kept automatically and the template opens.
- With two or three choices, the owner keeps one. A failed or slow draft does not hide the others.
- A brief has at most three running or successful drafts. A failed one can be retried with the same or
  another model until the first save.
- On start-up, drafts still marked `running` are marked `failed` as interrupted.
- Chat changes, **Accept** and **Suggest improvements** stay single waiting requests.

- **Why:** Drafts continue when the page is closed, and each one shows up as soon as it is ready.
- **Rejected:**
  - *One waiting request per draft (recommended):* simpler and like the rest of the app, but the owner
    preferred server jobs.
  - *One streaming request:* a new technique here, and reopening the page still needs a status read.
  - *A single draft that waits as today:* less change to the common case, but two ways to create a template,
    and the brief is lost if the page closes.
- **Accepted risk:**
  - This is the app's first job system, and it assumes one server process.
  - A call cut off by a restart may be charged but not logged.

### 3. Template AI calls wait 10 minutes and are not resent

We decided to set a 10-minute time limit and no automatic SDK retries for the first draft, chat changes,
**Accept** and **Suggest improvements**. The single retry for an unusable design (0002 #9) stays.

- **Why:** The owner never pays twice without knowing.
- **Rejected:**
  - *The SDK defaults:* survive short outages, but a draft can wait 30 minutes and be charged more than once.
  - *5 minutes:* failures show sooner, but a slow high-effort draft may be cut off after it is charged.
- **Accepted risk:** A short provider overload shows as an error that the owner retries.

### 4. Every capable model is offered, including those without enforced structure

We decided to offer each switched-on model whose provider has a key and which can do what the action needs.
DeepSeek and OpenAI are unlocked for all features, also as Settings defaults.

- Blocked models are shown with the reason. A model that cannot read images is not offered for a draft from a
  reference image, or for **Suggest improvements**.
- Designs from every model pass the same contract check, with one retry, and the same stress test and
  contrast check at save.
- An error message names the model. Nothing is passed to another model (0011 #7).
- One opt-in live template test per provider is added during the build. It is run only with the owner's
  permission.

- **Why:** A model added on the models screen works on templates without further steps, as the spec requires.
- **Rejected:**
  - *Two retries for models without enforced structure:* fewer failures, but up to three paid calls and a
    longer wait.
  - *Offering a model only after it is marked as tested:* contradicts the spec.
- **Accepted risk:** Some drafts from DeepSeek may fail or cost two calls.

### 5. A template keeps its choices in one column

We decided to add `templates.ai_choices`, a JSON value with model and effort per action.

- The keys are the existing features `template_create`, `template_edit` and `template_suggest`.
- A choice is saved when the next request of that action is sent.
- **Accept** uses the chat's choice, because it is a design change like any other.
- An empty value means the Settings default, so existing templates need no data change.
- If a remembered model can no longer be used, the builder says so and selects the Settings default before
  anything is sent. It does not stop the model from being switched off.
- Duplicates and brand copies carry the choices. The zip export does not, so an imported template starts from
  the Settings defaults.

- **Why:** Little code, stored like the Settings defaults.
- **Rejected:**
  - *A table with one row per template and action:* queryable and able to protect models in use, at the price
    of another table and join.
  - *Saving as soon as the picker changes:* nothing is forgotten, but it needs one more route.
  - *Suggest's choice for Accept:* one model both suggests and applies, usually at a higher cost.
- **Accepted risk:** A changed choice that is never used is forgotten.

### 6. A failed request's cost is read from the call log

We decided that error responses stay as they are. After a failed chat change or suggestion, the page reloads
the template and shows the cost of its latest logged call. A failed draft keeps its cost on its own row.

- **Why:** A smaller change, and the log already holds the cost.
- **Rejected:**
  - *Cost and model in the error response (recommended):* exact, but changes the error shape and the AI code
    that raises it.
- **Accepted risk:**
  - If two tabs send requests for the same template at once, the wrong call can be shown.
  - A request that failed in two calls shows only the last one. The template total stays correct.

### 7. The draft rows are the record of the comparisons

We decided that each candidate row keeps model, effort, status, cost and waiting time for good, and that the
request records the kept candidate and the save time. The summary is a query over these rows, shown on the
builder list page beside the cost tables.

- A comparison is a saved request with at least two successful drafts. The kept draft is fixed at the first
  save.
- "Compared", "kept" and the average cost and time use the successful drafts of comparisons only. Failed
  drafts are shown as a separate count.
- The waiting time runs from job start to finish, including the retry.

- **Why:** One place for the facts, and the figures compare like with like.
- **Rejected:**
  - *A separate results table:* cleaner lifetimes, but the same facts in two places.
  - *New columns on `ai_calls`:* useful for all features, but one draft can be two calls, which complicates
    every average.
  - *Counting failures as compared and not kept:* mixes reliability with design quality.
  - *Averages over single drafts too:* more data, but the columns would describe different sets.
  - *The summary on the models page or its own page:* one more screen to visit for one table.

## Interface changes

### Endpoints

Builder routes are under `/api/builder`.

| Endpoint | Change | Purpose | Request → Response | Decision |
|---|---|---|---|---|
| `POST /templates/drafts` | New | Save the brief and start one to three drafts | style, name, prompt, reference_id, `[{model, effort}]` → 202 request | #1, #2 |
| `GET /templates/drafts` | New | List unfinished briefs | none → requests | #1 |
| `GET /templates/drafts/{id}` | New | Read progress | none → request, drafts (status, model, effort, cost, time, error), total cost | #2 |
| `POST /templates/drafts/{id}/candidates` | New | Retry, or try another model on the same brief | `{model, effort}` → 202 draft; 409 after the first save or with three drafts | #2 |
| `POST /templates/drafts/{id}/candidates/{cid}/preview` | New | Preview a draft with the shared sample content and palette | preview options → HTML | #1 |
| `POST /templates/drafts/{id}/candidates/{cid}/keep` | New | Keep a draft, or switch to another before saving | none → template state; 409 after the first save | #1 |
| `DELETE /templates/drafts/{id}` | New | Discard a brief that never became a template. Its costs stay logged | none → 204 | #1 |
| `POST /templates` | Changed | Only duplicates now. The New template form moves to `POST /templates/drafts` | `from_template_id`, name → outcome | #2 |
| `POST /templates/{tid}/chat`, `/suggest`, `/accept` | Changed | Use the sent model and effort and remember them. The builder page is the only caller | existing body plus `model`, `effort` → unchanged | #5 |
| `GET /templates/{tid}` | Changed | Also give the choices, a note if one cannot be used, and the drafts until the first save | adds `ai_choices`, `drafts` | #1, #5 |
| `POST /templates/{tid}/save` | Changed | The first save also clears the drafts' designs and fixes the kept one | unchanged | #7 |
| `GET /meta` | Changed | Give the models per action with provider, price, blocked reason and default | adds `ai_options` | #4 |
| `GET /model-results` | New | The model summary | none → per model and effort: compared, kept, failed, average cost and time | #7 |
| `GET`, `PUT /api/settings/ai-features` | Changed | DeepSeek and OpenAI are no longer blocked | unchanged | #4 |

### Data schema

![Schema changes](diagrams/0012-schema.svg)

Migration `0009` adds `template_draft_requests`, `template_draft_candidates` and `templates.ai_choices`.
Existing rows need no change. A request's `template_id` has no foreign key to `templates`, because the
template may not exist yet.

### Package interactions

![Package interaction changes](diagrams/0012-packages.svg)

No package is added or removed. `builder` runs the draft jobs and passes the chosen model and effort to `ai`.

## Consequences

- **Positive:**
  - The owner can compare Claude, DeepSeek and OpenAI layouts on the same brief and see what each costs.
  - The brief and the unkept drafts survive closing the page.
  - A model added to the catalogue can be used on templates at once.
  - Existing templates need no migration of data.
- **Negative:**
  - Background jobs and polling add code that the app did not have, and need their own tests.
  - Briefs that are never saved or discarded stay in the database with their drafts.
  - Three drafts cost up to three times as much, or more with retries.
  - Existing tests must change, which needs the owner's explicit approval first. These include
    `test_blocked_choices_give_reason` and `test_settings_page_shows_locked_models`, which check the lock, and
    tests that create a template through `POST /templates`.
- **Deferred:**
  - Guided inputs such as mood and style (task 3).
  - Side-by-side results for chat changes and suggestions.
  - Running chat and suggestions as jobs.
  - Choosing models for brand and creative features outside Settings.
  - Recommending or selecting a model automatically.

## Open points to settle during build

**Approved by the owner on 2026-12-28**

- Changing the existing tests that these decisions make outdated: the two lock tests, and tests that create a
  template through `POST /templates`. Any other failing test is still reported first.
- Running the new live template tests (decision 4), one per provider, although they cost money.

**Settled during build**

- The `/templates/drafts` routes are declared before `GET /templates/{tid}`.
- `ai_configured` is true when any offered model's provider has a key.
- The adapter cache has a lock, and sample images are written aside and then moved into place.
- At most 6 drafts are designed at once, over all briefs. The waiting time starts when a draft gets its turn.
- The costs table calls a template ID without a template "(unfinished brief)".
- Tests use `ModelBackend`, a fake that answers by model.

**Details added to the decisions**

- #1: discarding a brief sets `discarded_at` (a column the schema diagram does not show) and clears the designs.
  The rows stay, so its failed drafts still count in the model results (#7).
- #1: a draft still running at the first save or a discard gets the status `dropped`. Its cost is recorded, and it
  counts neither as compared nor as failed.
- #2: a brief started with one choice keeps its first successful draft by itself, also after a retry.
- #2: starting a draft is refused at once for a missing price or key, or a model that cannot read the reference
  image. Errors from the model, and unusable designs, show on the draft.
- #3: the 10 minutes is the SDK's time limit, which measures silence. An answer that keeps arriving can take longer.
- #5: the builder sends a model and effort only when the owner changed them, so an untouched action keeps
  following the Settings default.
