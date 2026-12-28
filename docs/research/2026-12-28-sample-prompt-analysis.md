# Analysis: Sample Prompts for Template Generation

Date: 2026-12-28 · For: Task 3, guided template prompting, in [2026-12-27-guided-prompting-models-and-brand-kits.md](../brainstormings/2026-12-27-guided-prompting-models-and-brand-kits.md) · Related: [2026-12-28-complete-first-drafts.md](../improvements/2026-12-28-complete-first-drafts.md)

Status: **input for the spec, nothing here is decided.** Findings are marked as evidence; the inputs and
guardrails are proposals.

## Question

The owner generated 20 template prompts with an AI (see [Appendix](#appendix-the-prompts)). What is good about
them, which parameters can guided inputs take from them, and which parts lead to poor templates? The goal is
template generation that works well whichever AI model is used.

## Summary

- The prompts are written for image generators. The builder writes HTML and CSS in brand colours and cannot make
  photos. **Use their vocabulary for the guided inputs, not the prompts themselves.**
- They describe a background only. Product, offer, button and text treatment are missing.
- "No text", "no logos" and "empty" are now handled. Real places, named colours and fixed empty areas are not.
- Poor results came from Claude as well as other models, so the checks should apply to every model.

## Evidence

- All 21 stored AI first drafts were rendered again locally, in the light and dark sample palettes, without AI
  calls.
- Eight of the 20 prompts appear to have been used already. Two are confirmed by the stored brief (satin, desert).
  The other six are matched by template name and note, because older briefs were not stored.
- **Limits:** only two of the stored drafts come from a model other than Claude (DeepSeek V4 Pro and GPT 6.2 Sol).
  Drafts that were not kept have been deleted, so models cannot be compared on the same brief.

## What is good about the prompts

- Each covers surface, light, mood and empty space, which maps well to form inputs.
- The mood words are specific, such as "quiet luxury" or "industrial".
- All 20 leave room for copy.
- Each has one idea, so the background does not compete with the product.

## Suitability for templates

| Suitability | Prompts | Seen in stored drafts |
|---|---|---|
| **Good:** CSS can draw it | Obsidian gradient, frosted glass, brass podium, midnight blue, black lacquer, ivory plaster | Frosted glass worked in all five styles; the obsidian gradient worked as a chat change |
| **Partial:** becomes a stylised version | Velvet, bronze, desert, misty forest, satin, silk, liquid gold, concrete | Velvet looked good; the forest became flat tree shapes; the satin almost vanished |
| **Poor:** needs a photo | Terrace, penthouse, infinity pool, marble, travertine with palm shadows, candlelit onyx | The terrace draft failed |

Prompts not seen in a stored draft are placed by judgement. All 20 suit AI picture generation, which is parked.

## Parameters

### Found in the prompts

| Parameter | Suggested options | Proposed as an input? |
|---|---|---|
| Mood | Calm, opulent, moody, futuristic, warm, industrial, playful, energetic | Yes |
| Background | Plain, gradient, glass panels, soft folds, brushed metal, podium or stage, abstract landscape | Yes, only what CSS can draw |
| Light | Even, soft glow, side light, spotlight, light streak | Yes |
| Visual style | Minimal, editorial, geometric, 3D-like | Yes, or merged with mood |
| Empty space | Top, centre, left, right, bottom | Replace with text placement |
| Colour | Emerald, champagne, amber | No, the brand kit decides |
| Camera and render | 85mm, bokeh, 8k, octane | No, they have no use in CSS |

"Playful" and "energetic" are additions: the prompts are nearly all "luxury", which will not suit every client.

The brainstorm asks whether "lighting" belongs. **The evidence suggests it does**: it visibly shaped the podium,
velvet and bronze drafts.

### Missing from the prompts

| Parameter | Options |
|---|---|
| Main focus | Product, offer, headline, quote |
| Product | Size, position, cut-out or photo |
| Tone | Follow the brand, always light, always dark |
| Text treatment | Directly on the background, on a solid card, on a glass card |
| Type character | Elegant serif, clean sans, bold display |
| Brand colour strength | Accents only, balanced, dominant |
| Density | Airy, balanced, packed |
| Shape language | Sharp, rounded, pill |

### Proposed first set

Six optional inputs, each defaulting to "Let the AI decide": **mood, background, light, tone, main focus and text
placement**, plus a free-text box. The others can wait until there is a need for them.

## What produces poor results

| Wording | What happened | Handled today? |
|---|---|---|
| "No text, no logos", "empty center" | Likely cause of the missing or hidden fields in both incidents (`9afe8464c2a8`, `e68d6e9e5aa3`) | Yes: prompt rule, check and one retry |
| "No objects" | Not seen. Could make a model leave out the product | Mostly, by the same check |
| Real places | Terrace (`d90e0ef719fc`): the product image slot was used as the background photo, and the offer card covered the product | **No.** The draft passes as complete |
| Named colours, "dark", "moody" | Colours follow the brand. In the dark palette, the bronze (`d933cbdef356`) and a moody podium (`697d8055478d`) turned pale, and the desert turned yellow and turquoise | **No** |
| "Left third", "upper half" | Velvet (`3d0b6385eaf1`): the offer was squeezed into a column about 300 px wide. Desert (`e68d6e9e5aa3`): the top half stayed empty | **No** |
| Glass, gradients, textures | In 14 of 21 drafts, the contrast of at least one text could not be checked | **No.** Only reported as unknown |

The pale backgrounds happen when a design uses the brand's text colour as a dark background: on a dark brand, the
text colour is light.

**Separate defect, not caused by the prompt.** In the satin draft (`9afe8464c2a8`, DeepSeek V4 Pro) the design
centred the product, but the tool's own positioning replaced the design's `transform`
([compiler.py](../../src/marketing_automations/design/compiler.py)). The product landed at the bottom right and was
dragged back by hand. It needs its own improvement.

## Proposed guardrails

Models differ most where a prompt leaves room for interpretation, so the tool should decide more and check more.

**Before sending (fits Task 3)**

1. **Build the request from the inputs**, with content, layout and look as separate sections in a fixed order.
2. **Check the free text.** Flag camera terms, "no text", named colours and real places, and show the owner what
   will change. Word rules are enough; no AI call is needed.
3. **Add three rules to the system prompt:**
   - The product slot is only for the product.
   - Never use the text colour as a large background.
   - Turn real places into abstract shapes.

**After the draft (fits a separate improvement, because it protects every draft)**

4. **Check the rendered draft, not only its code:** the product is visible and uncovered, the text is large enough,
   and the design is readable on a light and a dark palette.
5. **Measure contrast from the rendered pixels** when text sits on a gradient or glass.

### Example

The desert prompt as a built request for the Offer / sale style:

> **Content:** offer (main focus), product image, promo code, CTA.
> **Layout:** product in the upper half, offer card below, nothing covering the product.
> **Look:** calm and cinematic; abstract layered dunes; soft glow on the horizon; tone follows the brand.

This has not been tried on a model.

## Open questions

- Are six inputs few enough for a non-expert?
- Should visual style be its own input, or part of mood?
- How do free-form reference tags map to these inputs? The library holds only "leather", "lifestyle" and "wallet"
  today, and none of them matches an option above.
- Should flagged free text be changed automatically, or only pointed out?
- When a rendered check fails, should the tool retry or only warn? A retry is a second paid call.

## Appendix: the prompts

Numbered here for reference, with the wording unchanged.

1. A polished black marble surface with subtle gold veining, soft directional light from the upper left, deep shadows, vast negative space in the upper right for headline copy, moody and opulent, editorial product photography style, 85mm lens, shallow depth of field, no text, no logos, no watermarks.
2. Flowing champagne-colored silk fabric with gentle folds, warm diffused lighting, soft highlights and deep creases, luxurious and serene mood, empty space in the center for overlay, shot on medium format film, fine grain, no text, no logos.
3. A smooth obsidian-to-charcoal gradient background with a faint amber glow in the lower corner, ultra-minimal, premium dark mode aesthetic, vast clean space for typography, cinematic lighting, 8k render, no objects, no text.
4. An empty luxury terrace overlooking a blurred city skyline at golden hour, warm amber light, travertine stone floor, soft bokeh, aspirational and calm mood, generous negative space in the sky area, 35mm lens, no people, no text, no logos.
5. A deep emerald velvet curtain with soft folds, dramatic side lighting, rich shadows, theatrical and exclusive mood, empty space on the left third for copy, editorial fashion campaign style, no text, no logos.
6. A single brushed brass podium on a seamless warm grey backdrop, soft studio lighting, subtle reflection, premium product base plate, ample empty space above for headline, 3D render, octane, no text, no logos.
7. Translucent frosted glass panels with soft blue-white light refraction, clean geometric composition, calm and futuristic luxury mood, large empty area in the center, 3D render, soft shadows, no text, no logos.
8. An empty desert dune landscape at dusk, deep plum and burnt orange sky, soft wind-blown sand texture, vast negative space in the upper half, cinematic and serene, wide-angle, no people, no text, no logos.
9. A glossy black lacquer surface with a single soft light streak, ultra-minimal, high-end automotive campaign aesthetic, deep contrast, empty space in the upper right, macro lens, no text, no logos.
10. A textured ivory plaster wall with soft natural window light, gentle shadow gradient, warm neutral palette, quiet luxury mood, vast clean space for typography, editorial interior photography, no text, no logos.
11. A deep midnight blue velvet-textured background with a faint silver mist, subtle grain, mysterious and premium mood, centered empty space, cinematic lighting, no objects, no text, no logos.
12. A travertine stone surface with soft palm leaf shadows cast across it, warm afternoon light, Mediterranean luxury mood, empty space in the lower half, 50mm lens, no text, no logos.
13. Slow-moving liquid gold waves on a dark background, soft specular highlights, opulent and hypnotic mood, clean empty space in the upper third, 3D render, no text, no logos.
14. An empty penthouse interior with floor-to-ceiling windows, blurred dusk skyline, soft interior ambient light, sophisticated and aspirational, large negative space on the glass area, architectural photography, no people, no text, no logos.
15. A raw charcoal concrete wall with subtle texture, dramatic side lighting, industrial luxury mood, vast empty space for copy, minimal and moody, 85mm lens, no text, no logos.
16. A pearl-white satin fabric backdrop with soft ripples, gentle iridescent sheen, bridal luxury aesthetic, clean empty center, soft studio lighting, no text, no logos.
17. An empty infinity pool edge at twilight, deep emerald water, soft reflection of warm lights, exclusive resort mood, negative space in the upper sky area, wide-angle, no people, no text, no logos.
18. A brushed bronze metallic surface with warm directional light, subtle grain, premium watch-campaign aesthetic, deep shadows, empty space in the center, macro photography, no text, no logos.
19. A soft-focus misty forest in muted sage and grey tones, diffused morning light, quiet and exclusive mood, vast negative space in the upper half, cinematic depth, no people, no text, no logos.
20. A dark onyx table surface lit by soft warm candlelight from the side, deep shadows, intimate luxury mood, empty space in the upper right for copy, editorial still life style, no text, no logos.
