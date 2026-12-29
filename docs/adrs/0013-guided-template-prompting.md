# ADR 0013: Guided Template Prompting

- Status: Accepted
- Date: 2026-12-29
- Related spec: [guided-template-prompting](../specs/guided-template-prompting.md) (task 3 of the
  [2026-12-27 brainstorm](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md))
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#2 settings, #4 colour roles, #11 frontend),
  [ADR 0007](0007-reference-library.md) (#5 tags), [ADR 0012](0012-template-model-choice.md) (briefs and drafts).
  **Changes ADR 0012:** a single draft is no longer kept automatically (#2), the limit of three drafts is per
  round instead of per brief (#2), and results compare drafts of one round instead of one brief (#7).
- Changed by: [2026-12-29-visual-examples-for-guided-inputs](../improvements/2026-12-29-visual-examples-for-guided-inputs.md) (#1: a new option also needs a drawing)

## Context

The owner wants to describe a design by choosing options, make use of reference tags, get a warning about
wording that gives poor results, and compare drafts over several rounds.

How it works today:

- A brief is one row with one prompt. There are no rounds, and at most three drafts per brief.
- The request text sent to the AI is not stored.
- Tags have no effect on drafts.
- The AI never sees brand colours. Nothing in the code knows whether a brand is light or dark.
- A design that should be dark can only borrow a brand colour, usually `text`. On a dark brand that colour is
  light, so the design turns pale.
- What is typed into the form is lost on leaving the page.
- The frontend has no unit tests. JavaScript is tested only through slower browser tests.

Background jobs, polling and dropping the unkept drafts at the first save stay as decided in ADR 0012.

## Decisions

### 1. The guided inputs are defined in one Python registry

We decided to define the seven inputs in `design/guided.py`, next to the styles.

- Each option holds its label, explanation, matching tag words and request wording. A main focus option also
  names the field it needs, so "Quote" is offered only for styles with a testimonial.
- The form gets the registry through `/meta`, as it gets the styles. The request and the tag matching use the
  same entries.
- A tag word belongs to one option only, which a test checks. "Podium" and "stage" both match "Podium or stage".
- A tag is sent as a theme hint, unless the option it matches is the one chosen.

- **Why:** One entry changes the form, the matching and the request together, and tests can check it.
- **Rejected:**
  - *A JSON data file:* wording can be edited without Python, but it needs a loader and validation, and mistakes
    only show at start-up.
  - *A database table:* options could be edited in the app, but it needs a migration and a screen, and own
    options are out of scope.
- **Accepted risk:** Adding an option needs a code change.

### 2. The server builds the request and checks the wording

We decided that one route returns both the request text and the findings. The form calls it shortly after typing
stops.

- The request has three sections in a fixed order: content, layout and look. The same function builds the text
  that is shown and the text that is sent.
- The text is stored with its round when the round starts, and every draft of that round sends the stored text.
- The request says that chosen inputs take priority over the free text, the tags and the reference image.
- Inputs are checked again when a round starts. An unknown option, or a main focus that the style does not
  have, is refused.
- The automatic retry of an unusable or incomplete design still adds its own correction text.

- **Why:** The shown and the sent request cannot differ, and the rules get fast unit tests.
- **Rejected:**
  - *The check in the browser:* findings appear at once, but the word rules sit in code with only slow tests.
  - *Both in the browser:* no new route, but the server must trust the text it receives.
- **Accepted risk:** Findings appear after a short delay.

### 3. Colours and places are found with two kinds of word list

We decided to use short lists that we maintain ourselves.

- Clear words, such as "navy", are always flagged.
- Words with other meanings, such as "gold", "rose" or "champagne", are flagged only beside a visual word, such as
  "deep" or "background". "Gold standard" is not flagged.
- Real places use the same approach. Camera terms, absence wording and fixed empty areas are plain phrases.
- The 20 sample prompts from the [analysis](../research/2026-12-28-sample-prompt-analysis.md) and a set of
  harmless phrases are the test cases.

- **Why:** Few false findings, so the owner keeps reading them.
- **Rejected:**
  - *Flagging every listed word:* misses less, but "orange juice" must be dismissed each time.
  - *Large ready-made lists:* cover the most words, but add a dependency and flag words such as "linen" or "snow".
- **Accepted risk:** Some colours and places are missed. The lists are English only.

### 4. A fixed tone swaps the brand's background and text colours

We decided to add `tone` to the template settings: `follow`, `dark` or `light`. The tool applies it when it
compiles a design.

- "Dark" uses the darker of the brand's `background` and `text` as the background and the lighter one as the text.
  "Light" does the opposite. A brand that already has that tone does not change.
- After a swap, `surface` and `muted_text` are worked out again, and brand overrides of these two are ignored.
  The `on_*` colours stay as they are.
- A chosen tone is set by the tool on the first draft, whatever the AI returns. It is also stated in the request,
  so that shadows and light fit it.
- If the tone is left on **Let the AI decide**, the AI may set it, for example from a dark reference.
- The owner can change it later with a control in the editor, or through the chat.
- Previews, the stress test, the Generate page and exports follow the setting. Existing templates have none and
  follow the brand.

- **Why:** It works the same with every model, survives chat changes, and keeps the contrast between text and
  background.
- **Rejected:**
  - *Fixed near-black and near-white:* the most predictable, but drops the brand's own background colour.
  - *Only instructing the AI:* the smallest change, but models follow it unevenly and a chat change can undo it.
  - *No control in the editor:* every tone change would be a paid request, or need a new round.
- **Accepted risk:**
  - A brand has one logo, which may not show on the opposite tone.
  - A dark brand colour can fade on a dark background. The navy of the light sample palette has a contrast of only
    about 1.5:1 there. The stress test checks text only, so it does not report this.

### 5. Rounds have their own table

We decided to store each round in `template_draft_rounds`, with its inputs, used tags, removed tags, free text and
request text. Each draft points to its round.

- The brief keeps what does not change between rounds: name, style and reference. Changing the style or reference
  starts a new brief.
- Round rows stay after the first save. Together with the draft rows and the kept draft, they are the usage record
  that the spec asks for.
- What changed since the round before is worked out when it is read, not stored.

- **Why:** One place for the facts of a round, which are easy to query later.
- **Rejected:**
  - *Columns on each draft:* no new table, but the same inputs are stored up to three times.
  - *One brief per round:* reuses today's rows, but the brief's key is the template ID, so both tables and the
    routes would have to be rebuilt.

### 6. A retry stays in its round, and a new round is a separate action

We decided on two actions.

- **Try again** and **Add a model** stay in a round and send its stored request. A round has at most three running
  or successful drafts.
- **New round** sends the current form, with one to three models. There is no limit on rounds.
- Both are possible until the first save, also after a draft has been kept.

- **Why:** Drafts of one round always had the same request, so comparing them is fair.
- **Rejected:**
  - *Always a new round:* one rule, but a retried failure is no longer compared with the drafts it was asked for
    with.
  - *The tool decides from what changed:* one button, but the owner cannot tell beforehand what will happen.
- **Accepted risk:** Two buttons need a clear explanation.

### 7. The owner always chooses the draft, with the form beside the rounds

We decided that no draft is kept automatically, not even a single one. The drafts page shows the form on the left
and the rounds on the right, newest first.

- It is the same form component as on the start page, with the style and reference locked.
- **Start a new brief** opens the start page with the current inputs filled in.
- **Use these inputs** on a round copies its inputs, tags and free text into the form.

- **Why:** Another round is one step away at the moment the owner judges the draft.
- **Rejected:**
  - *Automatic keeping in round one:* saves a click, but takes the owner away from the form before they have judged
    the draft.
  - *The form above the rounds:* works in narrower windows, but needs scrolling between form and drafts.
  - *The form on its own page:* the least layout work, but the earlier drafts are out of sight.
- **Accepted risk:** One more click per template, and the page needs a wide window.

### 8. Unsent inputs are kept in the browser

We decided to save the form in the browser's local storage: one entry for a new brief and one per existing brief.

- It includes dismissed findings, so they do not return for the same wording.
- If the browser has no entry, the form is filled from the latest round.
- The entry is removed when the brief is discarded or the template is first saved.

- **Why:** Little code, and a form without a brief needs no place on the server.
- **Rejected:**
  - *Autosave on the server:* works on every computer, but needs a place for forms without a brief, and clean-up.
  - *Keeping only sent rounds:* no extra code, but unsent changes are lost, which the spec does not allow.
- **Accepted risk:** Unsent changes do not follow the owner to another browser or computer.

### 9. Old briefs become round one, and results count per round

We decided that the migration gives each existing brief one round, with its prompt as free text and no guided inputs.

- Old rounds have no stored request text. It is built when a draft is first retried in such a round.
- A comparison is the round of the draft that was kept at the first save, if it has at least two successful drafts.
  Failed drafts of all rounds are still counted separately.

- **Why:** Results and pages need no special case for old briefs, and earlier comparisons keep counting.
- **Rejected:**
  - *Leaving old briefs without a round:* changes no data, but needs extra code for as long as they exist.

### 10. The three new AI rules are part of the general instructions

We decided to add them to the system prompt, worded for first drafts only, like the rule that a style's fields are
always included.

- The rules cover the product slot, the text colour as a large background, and real places.
- The system prompt also describes the `tone` setting, for first drafts and chat changes.

- **Why:** All template actions share one system prompt, which providers can cache.
- **Accepted risk:** The limit to first drafts is an instruction to the AI, not something the tool enforces.

## Interface changes

### Endpoints

Routes are under `/api/builder`. The builder pages are their only callers.

| Endpoint | Change | Purpose | Request → Response | Decision |
|---|---|---|---|---|
| `POST /templates/drafts/check` | New | Give the request text and the wording findings while the owner types. Stores nothing and calls no AI | style, inputs, tags, prompt, reference_id → `request_text`, `findings` (wording, place, reason, fix) | #2, #3 |
| `POST /templates/drafts/{id}/rounds` | New | Start another round with the current form | inputs, tags_used, tags_removed, prompt, one to three choices → 202 brief; 409 after the first save | #5, #6 |
| `POST /templates/drafts` | Changed | Start a brief and its round one. A single draft is no longer kept automatically | adds inputs, tags_used, tags_removed → 202 brief | #5, #7 |
| `GET /templates/drafts`, `GET /templates/drafts/{id}` | Changed | Also give the rounds. Existing fields stay | adds `reference_id`, `rounds` (inputs, tags, request text, what changed) and each draft's `round` | #5 |
| `POST /templates/drafts/{id}/candidates` | Changed | Retry or add a model within one round. The limit of three is per round | adds `round` → 202 draft; 409 after the first save or with three drafts | #6 |
| `GET /templates/{tid}` | Changed | Each draft also shows its round | adds `round` to `drafts` | #5 |
| `PUT /templates/{tid}/controls` | Changed | Accept the tone setting. Templates without it follow the brand | `settings.tone` → unchanged | #4 |
| `GET /meta` | Changed | Give the form its inputs and options | adds `guided_inputs` | #1 |
| `GET /model-results` | Changed | Compare only drafts from the kept draft's round | unchanged | #9 |

The API keeps the name `prompt` for the free text. It is stored in the column `free_text`.

### Data schema

![Schema changes](diagrams/0013-schema.svg)

Migration `0010` adds `template_draft_rounds` (one row per brief and number) and
`template_draft_candidates.round_id`, creates round one for each existing brief, and then removes
`template_draft_requests.prompt`.

### Package interactions

![Package interaction changes](diagrams/0013-packages.svg)

No package is added or removed. `design` holds the inputs and the tone swap. `builder` builds the request, checks the
wording and runs the rounds. The swap happens inside the compiler, so `creatives` and `brand` call it as before.

## Consequences

- **Positive:**
  - A non-technical user can ask for a draft without writing a prompt.
  - The exact request of every round is on record.
  - Designs keep a chosen tone on light and dark brands, with any model.
  - Model results compare only drafts that had the same request.
- **Negative:**
  - The drafts page becomes the most complex page of the builder, without JavaScript unit tests.
  - The word lists need upkeep.
  - There is no limit on rounds, so a template can become expensive. Its total cost stays visible.
  - Making a template with one model takes one more click.
- **Deferred:**
  - A second logo for the opposite tone, and a warning when a brand colour fades on it.
  - Checks on the rendered draft, such as a covered product.
  - Word lists in other languages.
  - A screen that summarises input and tag usage.

## Open points to settle during build

**Settled during build**

- #1: an option's label is always one of its tag words. A few synonyms were added, such as "luxury" for Opulent and
  "dark" for Always dark.
- #2: the form asks for the check 350 ms after the last change. A main focus that the style does not have is refused by
  the check too.
- #2: a free text is sent as "The owner's notes" in the look section. The line about priority names only what the
  request contains, and is left out when no input is chosen.
- #3: a word with other meanings is flagged only directly beside a visual word. A shade such as "deep" is part of the
  finding. Colours joined by "and", "to" or a comma are one finding, and so are absences in a row ("no text, no logos").
- #3: the fix for a real place replaces it with "abstract background" and sets **Background** to Abstract landscape. For
  "upper right", **Text placement** becomes Top.
- #6: a retry that names no round goes to the latest one.
- #7: setting a pre-selected input back to **Let the AI decide** counts as removing its tag.
- #8: the entry for a new brief is removed once it is sent, and its form moves to the entry of that brief. The chosen
  tab alone is not kept.

**Still open**

- The request wording of each option. The live check covered 12 of the 36 options, with one model and one draft each.
- "Soft folds" came out faint in the velvet draft. Its wording may need to ask for more visible folds.
- When the tone is left to the AI, it may fix one: it did in both live drafts that left it open (#4).

**Live check on 2026-12-29** (Claude Opus 5.5, high effort, one call per draft, $0.41 in total)

| Brief | Stored draft | New draft from guided inputs |
|---|---|---|
| Terrace, with "luxury terrace" left in the free text | Product slot used as the background, offer card over the product | Product uncovered, terrace turned into abstract shapes |
| Velvet, tone always dark | Offer in a narrow column, half the design pale on a dark brand | Dark on both brands, wider column. Folds faint, the last line of the offer slightly clipped |
| Desert | No visible product, yellow and turquoise on a dark brand | Product visible, dark on both brands. The navy button is faint on the light brand, as accepted in #4 |

**Approved by the owner on 2026-12-29:** changing these existing tests, which the decisions make outdated. Any other
failing test is still reported first.

- `test_single_draft_is_kept_automatically`, now `test_single_draft_is_kept_only_by_the_owner`
- `test_criteria_8_and_9_auto_kept_draft_shows_notice_and_fills_the_chat`, now `test_criteria_8_and_9_kept_draft_…`
- The shared helpers in `tests/fakes.py`, which rely on a single draft being kept
- The draft storage tests in `test_model_choice_units.py`
- `test_editor_pickers_and_costs` and `test_rename_a_reference_and_pick_it_in_the_builder`, which now click **Keep this
  one** (added with the test plan)
- The spec's live check with real models (above)
