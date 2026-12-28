# Brainstorm: Guided Prompting, Model Choice and Brand Kits

Date: 2026-12-27 · Previous: [2026-12-17-critique-and-usability.md](2026-12-17-critique-and-usability.md)

## Input
As given by the user, lightly condensed:
- Building a template through a prompt requires expert knowledge of what to prompt. An interface
  that asks for inputs such as "mood", "style" and "lighting" would greatly help a non-expert.
- Can the tags on a reference image be useful to the AI when generating a new template? Is there a
  way to undo adding tags to the prompt?
- Generate a colour-inverted logo during brand kit onboarding, for use when the original doesn't
  have good contrast with the brand colour scheme.
- There is only one brand kit per client. Many are needed.
- `prices.toml` is static. An automated way to keep LLM prices up to date is needed.
- Font selection differs between Template Builder and Brand Kits. Brand Kits needs the same
  dropdown as Template Builder.
- A way to choose the AI model during template creation (Claude Opus, Claude Sonnet, DeepSeek V4.1
  Flash, Google Nano Banana, comparable OpenAI models). Extensibility is key.

## Discussion

### Cycle topic
- **Fact:** the previous cycle agreed that ad performance insights (Meta and Google Ads) would be
  next. None of this input covers it.
- **Decision:** postpone insights and focus on templates and brand kits. Accepted consequence: the
  AI critique stays opinion-only, with no performance data behind it.

### Guided prompting and reference tags
- **Fact (user):** the main problem when prompting for a template is not knowing what to ask, rather
  than generic results or too many retries.
- **Decision:** reference tags pre-fill the guided inputs as removable chips.
- **Decision (user's addition):** if a draft made with the tags doesn't look good, the user can
  remove tags from the AI's input and retry.
- **Proposed and included in the task list:** keep the earlier draft, so the two can be compared.
- "Lighting" matters for photos but much less for a layout. Whether it belongs is left to the spec.
- Tagging and search of references was parked last cycle as scope creep. This cycle only uses tags
  as generation input; searching by tag is still parked.
- **Input for the spec (added 2026-12-28):** [analysis of 20 sample prompts](../research/2026-12-28-sample-prompt-analysis.md),
  with proposed inputs, wording that gives poor results, and guardrails. Nothing in it is decided.

### Model choice
- The request mixed two kinds of model. Text models (Claude, DeepSeek, OpenAI) can write an editable
  layout; Nano Banana generates pictures.
- **Decision:** model choice covers the template layout only, so Nano Banana is out of this cycle.
- **Fact (user):** the reason for wanting a choice is better designs, not lower cost or avoiding
  lock-in.
- **Assumption, untested:** other models design better layouts. Since the main problem is knowing
  what to ask, guided prompting may bring much of the improvement on its own.
- **Decision:** support all providers from the start, rather than running a trial first or starting
  with Claude models only.

### Model prices
- A wrong price makes the cost shown on AI calls wrong.
- An AI call is refused if its model has no price entry, so every new model needs one.
- **Decision:** the tool finds price changes and the user approves them, seeing old versus new. This
  includes prices for newly added models.

### Brand kits
- **Fact (user):** three needs all matter: sub-brands, campaigns or seasons, and trying out options.
- **Proposed and included in the task list:** a client holds several named kits, one marked as
  default. This serves all three needs with one feature.

### Alternative logo
- A literal colour inversion turns a blue logo orange, which is usually off-brand.
- **Decision:** use the client's own alternative logo if available; otherwise create a white or dark
  version.
- **Proposed and included in the task list:** the user approves the generated version, because
  multi-colour logos can lose detail.

### Font selection
- A consistency fix, small enough to do directly without a spec.

## Directions considered
### Option A: Better templates (guided prompting, model choice, price updates)
- Problem it solves: weak prompts, and no way to use other models.
- Value: high for guided prompting; unproven for model choice.
- Effort: L
- Risks: supporting several providers before knowing whether any designs better.
- Verdict: not chosen alone; included as part of Option D.

### Option B: Brand kit depth (several kits per client, alternative logo)
- Problem it solves: one kit per client, and logos that are hard to read on brand colours.
- Value: medium to high.
- Effort: M
- Risks: low, but prompting stays hard.
- Verdict: not chosen alone; included as part of Option D.

### Option C: Guided prompting and brand kits
- Problem it solves: the main confirmed problems in both areas.
- Value: high, and avoids relying on the untested model assumption.
- Effort: M–L
- Risks: model choice and price updates wait a cycle.
- Verdict: recommended, but rejected because the user wanted everything in this cycle.

### Option D: Everything
- Problem it solves: all seven input items, apart from picture generation.
- Value: highest if finished.
- Effort: L or more
- Risks: a long, half-finished cycle for one person. Reduced by ordering the tasks so each is useful
  on its own.
- Verdict: **chosen** by the user.

### Alternatives rejected within tasks
- **Models, trial first** (compare a few on the same briefs, support only the winners): recommended
  for its low effort, but the user chose all providers from the start.
- **Models, Claude only first:** rejected for the same reason.
- **Tags added automatically:** poor tags could skew results without the user noticing.
- **Tags added only on click:** easy to forget.
- **Fully automatic price updates:** a bad source could corrupt cost figures unnoticed.
- **Price reminder only:** still manual work.
- **True colour inversion of logos:** usually looks off-brand.

## Decided tasks for this cycle
In build order, as set by the user.

| # | Task | Type (use case / user story / enhancement) | Why now | Effort | Spec |
|---|------|------|---------|--------|------|
| 1 | **Model price updates (including new models):** find price changes and prices for newly added models, show old versus new, user approves | Enhancement | Each new model needs a price before it can be used, so this comes before task 2 | S–M | [spec](../specs/model-catalogue-and-price-updates.md) |
| 2 | **Model choice for template layouts:** choose a Claude, DeepSeek or OpenAI model per template, with cost visible and new providers easy to add | User story | The user expects better designs from a choice of models | L | [spec](../specs/template-model-choice.md) |
| 3 | **Guided template prompting:** optional inputs such as mood and style; reference tags pre-fill them as removable chips; remove any and retry, keeping the earlier draft for comparison | User story | The main confirmed problem in template creation | M | [spec](../specs/guided-template-prompting.md) |
| 4 | **Alternative logo:** upload the client's own, or approve a generated white or dark version, for use when contrast is poor | Enhancement | Fixes logos that are hard to read, and works with today's single kit | S–M | _not yet_ |
| 5 | **Several brand kits per client:** named kits with one default | Enhancement | Sub-brands, campaigns and trying out options all need it; must carry over the alternative logo from task 4 | M | _not yet_ |

**Direct fix, no spec:** Brand Kits uses the same font dropdown as Template Builder (S).

## Needs cross-cutting ADR
- **How are AI providers, their models and their prices described in one place?** Shared by tasks 1
  and 2. Settle it before writing their specs. It should make adding a provider or model easy.
  - Architecture: [ADR 0011](../adrs/0011-ai-model-catalogue.md) (Proposed, 2026-12-28).
  - **Scope added to task 1 by the ADR:** screens to add and edit providers and models, and to set the
    default model and effort per AI feature. The task 1 spec must cover them.

## Parked ideas
- **Ad performance insights (Meta and Google Ads):** postponed in favour of template and brand kit
  work.
- **AI picture generation, including Nano Banana:** a separate capability with a cost per image;
  this cycle covers layouts only.
- **Seasonal kits that inherit from a parent kit:** much bigger than several independent kits.
- **Searching references by tag:** still scope creep; tags are only used as generation input.

## Carry-forward
- **Decided this cycle (in build order):**
  - **Model price updates (including new models):** the tool finds prices and the user approves them.
  - **Model choice for template layouts:** Claude, DeepSeek and OpenAI, easy to extend.
  - **Guided template prompting:** inputs such as mood and style, pre-filled from reference tags as
    removable chips, with retry and draft comparison.
  - **Alternative logo:** the client's own, or an approved white or dark version.
  - **Several brand kits per client:** named kits with one default.
  - Plus a direct fix: the same font dropdown in Brand Kits as in Template Builder.
- **Parked:**
  - **Ad performance insights:** postponed from this cycle; still the biggest agreed topic not
    started.
  - **AI picture generation (Nano Banana):** layouts only for now.
  - **Seasonal kits that inherit from a parent kit:** too big for now.
  - **Searching references by tag:** scope creep for now.
  - **From earlier cycles:** automated inspiration library, layout "apply" from the critique,
    one-off per-creative tweaks, syncing base templates into brand copies, removing objects from
    photos.
- **Open questions:**
  - Which guided inputs matter for a layout? Does "lighting" belong?
  - Which specific models should be offered?
  - Should the critique rubric eventually be weighted by real performance data?
- **Things to watch:**
  - Whether other models really design better layouts than the current one. This is untested.
  - Whether guided inputs reduce retries, and which ones get used.
  - How often tags are removed before a retry. That shows whether they help.
  - How many kits each client ends up with, and why.
  - How often generated logos are rejected.
  - Whether five tasks was too many for one cycle.
