# Improvement: Visual Examples for the Guided Inputs

Status: Built · Date: 2026-12-29 · Improves: [guided-template-prompting.md](../specs/guided-template-prompting.md) · Brainstorm: [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) (Task 3) · Architecture: no new ADR; adds to [ADR 0013](../adrs/0013-guided-template-prompting.md) #1 that a new option also needs a drawing

## Problem

A non-expert can't tell what the options of **Mood, Look, Background, Light** and **Tone** would change, for
example "Futuristic" or "Opulent", or "Side light" or "Spotlight". They have to guess, or pay for a draft to find
out. It affects every template started from a reference or a text prompt.

## Findings

**Confirmed**

- **15 of the 27 options have no explanation.** The spec asks for one "where the meaning isn't obvious", and too
  many were judged obvious ([guided.py](../../src/marketing_automations/design/guided.py)).
- **An explanation shows only after choosing.** It appears under the dropdown for the chosen option, so options
  can't be compared ([brief-form.js](../../src/marketing_automations/static/builder/brief-form.js)).
- **Text alone is not enough.** All three Tone options have an explanation, and the owner still finds Tone unclear.
- **Simple drawings can show the difference.** A rough mock-up of all 27 options, drawn with HTML and CSS and no
  AI calls, gave three lessons:
  - Light needs a mid-tone or dark backdrop. A glow doesn't show on white.
  - Tone needs a light brand and a dark brand side by side.
  - Mood is the most open to interpretation. The AI gets only a short text, such as "Sleek, precise and
    technological".

**Cause (proven for the form):** the form explains too little, too late, and only in words.

**Not known:** how closely drafts follow each option. Only three stored rounds used guided inputs, and all three
chose the mood "Industrial". The live check in ADR 0013 covered 12 of all 36 options, with one draft each.

## Decisions

- **Pictures appear in the form and on a Style guide page.** Both use the same drawings.
- **The pictures are simple drawings, not AI drafts.** They show the same sample ad with one thing changed.
- **What the AI is asked does not change.** The drawings only explain.
- **The dropdowns stay.** "See examples" opens the pictures.

## Options considered

| Option | Effort | Verdict |
|---|---|---|
| **A: dropdown with "See examples"** | M + S + S | **Chosen.** Smallest change, and quick for someone who knows the options |
| B: a picture button replaces each dropdown | M + M + S | Rejected. Slower for a known option, and many existing tests would have to change |
| C: all pictures always visible | M + M + S | Rejected. The form gets very long, above all in the 380 px column beside the drafts |

Ideas rejected along the way:

- **Only a static Style guide page** (the owner's first idea): the owner would have to leave the form and remember
  what they saw. The page is kept as an addition.
- **Better texts only:** cheapest, but Tone shows that text is not enough.
- **Real AI drafts as examples:** the most honest, but about $4 for 27 drafts, and again when wording or models
  change. Drafts also differ in layout, which hides the effect of one option.
- **A live preview of the chosen combination:** a second design engine to maintain, and it would look more exact
  than it is.
- **Matching the AI wording to the drawings:** rejected by the owner. See [Things to watch](#things-to-watch).

## Tasks

### 1. Drawings and explanations (M)

**Drawings**

- One drawing per option, made with HTML and CSS in one shared frontend component. No image files and no AI.
- Every drawing shows the same small ad: a headline, a product and a button. Only the option differs.
- All use the light sample palette, because the brand kit decides the colours. Light and Moody may shade it darker.
- **Tone** shows two small ads, "Light brand" and "Dark brand", in the light and dark sample palettes. The colours
  are swapped as in ADR 0013 #4.
- A drawing shows only what the option's request wording says, so it doesn't promise more than the AI is asked for.
- The font stays the same, because a brand can replace it. The exception is Editorial, whose wording asks for
  refined type.

**Explanations**

Every option of the five inputs gets a short text. Texts marked "new" are a starting point.

| Input | Option | Explanation | The drawing shows |
|---|---|---|---|
| Mood | Calm | Quiet and balanced, with lots of space (new) | One soft shape, gentle transition |
| | Opulent | Rich and luxurious | Fine double border, layered depth |
| | Moody | Deep shadows, a little mysterious | Dark edges, heavy shadow |
| | Futuristic | Sleek and precise, like new technology (new) | Thin, exact lines and a ring |
| | Warm | Friendly and inviting, with soft shapes (new) | Large rounded shapes, soft light |
| | Industrial | Raw and solid, like a workshop (new) | Heavy blocks, hard shadows |
| | Playful | Light-hearted, with lively shapes (new) | Scattered dots, tilted product |
| | Energetic | Full of movement, with diagonals (new) | Diagonal bands, oversized headline |
| Look | Minimal | Few elements and lots of empty space (new) | Small product, no decoration |
| | Editorial | Like a magazine page | Serif headline, thin rules, clear grid |
| | Geometric | Built from circles, lines and blocks (new) | A circle and blocks behind the product |
| | 3D-like | Shapes with depth, highlights and shadows | A raised panel and button |
| Background | Plain | One flat colour (new) | One flat colour |
| | Gradient | One colour blending softly into another (new) | A smooth blend |
| | Glass panels | See-through, frosted panels | A frosted panel over soft colour |
| | Soft folds | Like draped fabric | Soft vertical folds |
| | Brushed metal | A metal surface with fine lines (new) | Fine lines with a sheen |
| | Podium or stage | A platform for the product | The product on a platform |
| | Abstract landscape | Layered shapes like hills or dunes | Three layered hills |
| Light | Even | The same light everywhere, no shadows (new) | Flat backdrop, no shadow |
| | Soft glow | A gentle halo behind the main element (new) | A halo behind the product |
| | Side light | Light from one side, shadow on the other (new) | Bright left, dark right, shadow to the right |
| | Spotlight | A beam on the main element, darker around it (new) | A cone of light on a dark backdrop |
| | Light streak | One narrow band of light | A narrow diagonal band |
| Tone | Follow the brand | Light or dark, like the brand itself | Light ad, dark ad |
| | Always light | A light background, also for dark brands | Two light ads |
| | Always dark | A dark background, also for light brands | Two dark ads |

The explanations are for the owner. They are not part of the request.

### 2. "See examples" in the form (S)

Each of the five inputs gets a **See examples** link, on the start page and beside the rounds. It opens a pop-up over
the page, so its width doesn't depend on the form.

```
+-- Mood ------------------------------ x --+
|  [drawing]  [drawing]  [drawing]  [drawing]*
|  Calm       Opulent    Moody      Futuristic
|  Quiet and  Rich and   Deep       Sleek and
|  balanced.. luxurious  shadows..  precise..
|  ... 4 more                               |
|                                           |
|  [Let the AI decide]                      |
|  The same ad with one thing changed. The  |
|  AI may draw it differently, in your      |
|  brand's colours.   Open the Style guide  |
+-------------------------------------------+
```

- Clicking an option selects it and closes the pop-up, with the same result as the dropdown. This includes the tag
  rules: **Let the AI decide** on a pre-selected input also removes its tag.
- The current choice is marked. Clicking it only closes the pop-up, so an input that came from a tag keeps its source.
- Closing with the x or Escape changes nothing. The pop-up works with the keyboard, and focus returns to the link.

### 3. Style guide page (S)

- A read-only page at `/style-guide` shows the five inputs, one section each, with the same drawings, names and texts.
- It repeats the line that the AI may draw it differently, and adds that choices can be combined.
- It is linked above the guided inputs and from the pop-up, which opens it at the matching section. Both links open a
  new tab, so the form stays as it is.
- It is not in the main menu, because it is only useful while making a template.

## Out of scope

- Changing the request wording, the options or the tag matching.
- **Main focus** and **Text placement**, which the owner did not find unclear.
- The Tone control in the editor. The preview beside it already shows the effect.
- Drawings in the colours of a chosen brand, or of several options combined.

## Acceptance criteria

- **AC1**: Every option of Mood, Look, Background, Light and Tone has an explanation.
- **AC2**: Every option of these five inputs has a drawing. A test fails if an option is added without one.
- **AC3**: Within one input, no two drawings look the same when rendered.
- **AC4**: Each Tone option shows a light and a dark brand. "Always light" shows two light backgrounds and "Always
  dark" two dark ones.
- **AC5**: **See examples** is available for these five inputs only, on the start page and beside the rounds.
- **AC6**: Choosing "Futuristic" in the pop-up closes it, sets the dropdown to "Futuristic" and puts the mood in the
  request.
- **AC7**: The pop-up marks the current choice. Closing it with the x or Escape changes nothing.
- **AC8**: For an input pre-selected by a tag, clicking the current choice keeps the tag as its source, and **Let the
  AI decide** removes the tag, as in the dropdown.
- **AC9**: `/style-guide` shows all 27 options with the same names, texts and drawings as the pop-up.
- **AC10**: The link in the pop-up opens the page in a new tab at the section of that input, and the form is unchanged.
- **AC11**: The pop-up and the page say that the AI may draw it differently.
- **AC12**: The request text for the same inputs is the same as before this improvement.

No live check is needed, because the request to the AI does not change.

## Parked

- **Matching the AI wording to the drawings.** Worth doing if drafts often miss their picture, most likely for Mood. It
  changes the drafts and needs a paid check.
- **Real drafts beside the drawings.** Kept templates could later serve as free examples, once enough of them used
  guided inputs.

## Things to watch

- Whether drafts look like the drawing of the chosen option. If they often don't, take up the parked wording change.
- Whether the owner uses more different options. So far, all three rounds chose "Industrial".
- Whether "Style guide" is confused with the **Style** dropdown, which decides the content. "Design guide" would avoid
  that.
