# Brainstorm: Creative Critique and Usability

Date: 2026-12-17 · Previous: [initial_brainstorming.md](initial_brainstorming.md)

## Input
The automated Visual Inspiration Library is parked. Meta's Ad Library often doesn't show creatives
good enough to learn from, and clients expect superbly made creatives. Its API also has few
filters, so it can't produce a well-curated list of ad creatives.

Pain points, as given:
- **Brand Kit:** when adding or editing a brand, the uploaded logo needs a way to be cropped. An
  option to remove its background is also wanted, if it's technically feasible.
- **Creative Generator:** the page doesn't show an HTML preview before generating (Template
  Builder and Brand Kits do), and it has no "Ask the AI to critique" button.
- **Logos:** a logo uploaded with a .JPEG extension is not accepted.
- **Template Builder:** using it is trial and error. "Ask the AI for changes" doesn't always do
  what the owner has in mind. Being able to drag elements (CTA, hook, headline and so on) could
  help.
- **Client tweaks:** clients sometimes ask for small changes, such as "make the headline font
  smaller", and that forces a change to the reusable template for one client. A brand-specific
  copy of a template could help, with the Generate page showing a brand's templates once the
  brand is selected.
- **References:** the "From a reference Ad" option in Template Builder should show reference
  images uploaded before, since one reference can produce many templates. A "reference image
  onboarding" page is also needed, next to Generate, Template Builder and Brand Kits. Scouting
  references by hand continues for now.
- **Product photos:** clients don't always supply product photos without a background. Example: a
  wallet held in a hand on a wooden background. Removing the hand would need AI, but simple
  background removal can be considered.

Goals:
- Judge a creative (visual style, hook text, call to action and so on): is it enticing enough to
  make a viewer click, without feeling excessive?
- Make generating creatives and templates easier.

## Discussion

### Judging quality
- **Fact:** the Generate page has no critique. Template Builder has an AI critique.
- **Assumption:** an AI critique can judge "enticing enough". There's no performance data behind
  it, so for now it's an informed opinion, not evidence. That makes the next cycle's topic
  (creative performance insights) the natural follow-up.
- **Who it's for:** the agency owner only, never clients.
- **Generic advice is a risk.** A fixed rubric reduces it: hook, CTA, visual style, amount of
  text, "too pushy?".
- **HTML or image?** The user first suggested critiquing the HTML preview, assuming it would be
  simpler and use fewer tokens. The product view is that the critic must judge what the viewer
  will see: text over the product photo, contrast, crowding, overflow. HTML alone doesn't show
  that.
- **Agreed split:** the user proposed it.
  - **Instant checks:** rule-based checks on the content (hook length, CTA length, amount of
    text). They're free and consistent, and can update as you type.
  - **AI review:** of the rendered creative, for visual style and "enticing without being pushy".
  - Critiquing the final image as well as the preview only matters if the two can differ, and if
    they can, that's a separate bug.
  - What input each part needs is for the architect.
- **Instant checks warn and never block,** with one set of limits that the owner sets. Rejected
  options: limits per brand (not needed yet) and blocking with an override (gets in the way of
  deliberate exceptions).
- **Apply:** the user wants the critique's suggestions to be applicable, as long as they can be
  undone. Options considered:
  - Apply copy only. **Chosen.**
  - Apply copy directly, and apply layout changes to a brand copy of the template. Rejected for
    v1, because it ties the critique to brand copies and makes v1 bigger.
  - Apply everything to this creative only. Rejected, because it brings back one-off layout
    tweaks.
  - Layout suggestions stay as advice, and the owner makes them in Template Builder.

### Generate page friction
- **Fact:** there's no live preview before generating.
- **Client tweaks:** about once a week, each for one creative. Only two clients so far.

### Template Builder trial and error
- **Fact:** "Ask the AI for changes" misses what the owner meant, mostly for **moving** elements
  and then resizing them.
- **Volume:** 3–5 new templates a week, so improvements to Template Builder pay off every week.
- **Alternative considered:** click an element, then give the AI an instruction scoped to that
  element. Cheaper, but rejected, because the failures are mostly about position and size, which
  dragging fixes directly.

### Brand-specific template copies
- **First pushback:** at one tweak a week for one creative, full template copies looked like
  overkill. Copies drift from the base template, and a one-off tweak on Generate seemed to fit
  better.
- **Decision:** the user kept brand copies in. This is a deliberate bet on growth: the need is
  real and expected to grow as clients are added, even though usage is low with two clients.
- **When the base template improves:** copies are not changed. They show a note when their base
  has changed since the copy was made. Rejected options:
  - Fully independent copies with only an origin marker: the owner wants to know about changes.
  - Offering to pull base changes into a copy: highest effort, and it risks clashing with the
    brand's own tweaks.

### Reference images
- **Fact:** references can't be reused today.
- This is a manual version of the parked reference library. The automated version stays parked
  because of quality problems with Ad Library.
- Tagging and search of references are left out to avoid scope creep.

### Image cleanup
- **Fact:** about 50% of client logos arrive without a transparent background. Product photos
  have the same problem.
- Logos and product photos need the same thing (crop, then simple background removal), so it's
  one feature used in two places.
- Removing hands or objects needs AI, and it's a different problem from removing a background.
- How well background removal works on non-plain backgrounds is an open question for the
  architect.

### Bug
- .JPEG logos are rejected. This is a direct fix with no spec, and not a task in this cycle.

### Volume
Answers an open question from the last cycle: 10–15 creatives and 3–5 templates a week.

## Directions considered

### Option A: See it and judge it (Generate page)
- **Problem it solves:** creatives can't be checked for quality before they're generated or
  sent.
- **Value:** directly serves the main goal of judging quality, and catches weak hooks and CTAs
  early.
- **Effort:** M. It reached L when apply covered layout changes, and came back to M with copy
  only.
- **Risks:** generic critique, reduced by the fixed rubric and the instant checks.
- **Verdict:** chosen, as task 1.

### Option B: Direct manipulation (Template Builder)
- **Problem it solves:** the AI missing what the owner meant when moving or resizing elements.
- **Value:** removes the largest source of trial and error, in a tool used 3–5 times a week.
- **Effort:** L.
- **Risks:** the largest effort in the cycle.
- **Verdict:** chosen, as task 2. Editing styles by hand and dragging on the Generate page are
  left out.

### Option C: Asset prep (image cleanup and reference library)
- **Problem it solves:** logos and product photos with backgrounds, and references that can't be
  reused.
- **Value:** time saved on half of all logos and on product photos, and a reference can produce
  many templates.
- **Effort:** M for image cleanup, S–M for the reference library.
- **Risks:** background removal may only work well on plain backgrounds.
- **Verdict:** chosen, split into tasks 3 and 5.

### Option D: Brand-specific template copies
- **Problem it solves:** one client's tweaks forcing changes to the shared template.
- **Value:** low today with two clients, and expected to grow.
- **Effort:** M.
- **Risks:** copies drift from their base template, reduced by the "base has changed" note.
- **Verdict:** first recommended for parking, then chosen at the user's call as a bet on growth
  (task 4).

### Option E: One-off per-creative tweaks on Generate
- **Problem it solves:** a client's one-off tweak to a single creative.
- **Value:** small at about one tweak a week.
- **Effort:** M.
- **Verdict:** parked. Brand copies cover the need for now, and drag (task 2) could later be
  reused here.

## Decided tasks for this cycle
Delivery order as agreed: 1 → 2 → 3 → 4 → 5.

| # | Task | Type | Why now | Effort | Spec |
|---|------|------|---------|--------|------|
| 1 | Generate page: live preview, instant checks (warn only, global limits), AI review of the rendered creative, apply copy suggestions with undo | user story | Main goal: judge quality before a creative goes out | M | [spec](../specs/generate-page-preview-and-critique.md) |
| 2 | Template Builder: drag to move and resize elements | enhancement | Moving and resizing are the main AI failures; 3–5 templates a week | L | [spec](../specs/template-builder-drag-and-resize.md) |
| 3 | Reference library: onboarding page, and picking a saved reference in Template Builder | user story | One reference produces many templates; scouting stays manual | S–M | [spec](../specs/reference-library.md) |
| 4 | Brand-specific template copies: create from a base template, list per brand on Generate, note when the base has changed | user story | Client tweaks expected to grow with more clients | M | [spec](../specs/brand-template-copies.md) |
| 5 | Image cleanup: crop and simple background removal for logos and product photos | enhancement | About 50% of logos, plus product photos, arrive with backgrounds | M | [spec](../specs/image-cleanup.md) |

Outside the cycle: fix the rejection of .JPEG logos (direct bug fix).

## Needs cross-cutting ADR
- **Undo and edit history for templates and creatives.** Tasks 1 (applying copy suggestions), 2
  (drag and resize) and 4 (editing brand copies) all need undo. Settle this before speccing those
  tasks. Settled in [ADR 0004](../adrs/0004-undo-and-edit-history.md), which also changes task 1:
  creatives become saved drafts.

Single-task questions for the architect, not cross-cutting:
- **Task 1:** what input the instant checks and the AI review each need (HTML preview or rendered
  image), with token cost in mind. The preview must match the generated output exactly.
- **Task 5:** whether background removal is feasible, and how good it is on non-plain backgrounds.

## Parked ideas
- **Automated visual inspiration library:** Ad Library quality is too low for what clients
  expect, and confidence in its ROI is low.
- **Applying layout suggestions from the critique:** v1 applies copy only, which keeps it simple
  and separate from brand copies.
- **One-off per-creative tweaks on Generate:** about one a week, and brand copies cover it. It
  could reuse drag from task 2 later.
- **Pulling base-template changes into brand copies:** high effort, and it clashes with brand
  tweaks. Revisit when there are more clients.
- **Instant-check limits per brand:** not needed with two clients.
- **Removing hands or objects from product photos:** needs AI, and it's a different problem from
  background removal.
- **Tagging and search of references:** scope creep for now.
- **Scoped AI instructions (click an element, then instruct the AI):** drag fixes the main
  failure more directly.
- **From the last cycle, still parked:** AI copywriting and template selection, batch variations,
  square and story sizes, publishing and approval workflow.

## Carry-forward
- **Decided this cycle:**
  - **Generate critique:** live preview, warn-only instant checks, AI review of the rendered
    creative, and applying copy suggestions with undo.
  - **Template Builder drag:** move and resize elements by dragging.
  - **Reference library:** an onboarding page, and reuse of saved references in Template Builder.
  - **Brand template copies:** listed per brand on Generate, with a note when the base template
    changes.
  - **Image cleanup:** crop and simple background removal for logos and product photos.
  - Plus a direct fix for .JPEG logos.
- **Next cycle's topic (agreed):** creative performance insights from Meta and Google Ads, and
  the use cases built on them. It's ahead of the inspiration library because confidence in that
  library's ROI is low. Performance data could also ground the AI critique, which is opinion
  only today.
- **Parked:**
  - **Automated inspiration library:** low ROI confidence, and Ad Library quality is poor.
  - **Layout "apply" from the critique:** v1 applies copy only.
  - **One-off per-creative tweaks:** covered by brand copies for now.
  - **Syncing base templates into brand copies:** notify only for now.
  - **Removing hands or objects from photos:** needs AI.
  - **Tagging and search of references:** scope creep for now.
- **Open questions:**
  - Should the critique rubric eventually be weighted by real performance data?
- **Things to watch:**
  - Whether applied critique suggestions get kept or undone. That shows whether the critique is
    useful.
  - Whether drag ends the trial and error in Template Builder.
  - How many brand copies appear as clients are added.
  - The quality of background removal on real client logos and photos.
  - Known volume: 10–15 creatives and 3–5 templates a week, with two clients.
