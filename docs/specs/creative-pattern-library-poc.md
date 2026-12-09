# Spec: Creative Pattern Library — Proof of Concept

Status: Draft for build · Date: 2026-12-09

## Background: the two libraries

The wider plan (see [initial_brainstorming.md](../initial_brainstorming.md)) describes two related
but separate things. They are easy to confuse, so to be clear:

- **Visual inspiration library** — *what* a creative should look like. A curated store of good
  design examples (collected from Pinterest, Behance, etc.) tagged by composition, colours and
  layout. Answers: "what look are we going for?"
- **Creative pattern library** — *how* we reproduce that look. Reusable design templates that take
  in content (a product photo, a headline, an offer, a CTA) and produce a finished, correctly-sized
  image — no designing from scratch, no AI image generation per post.

They feed each other over time, but they are not the same system. **This spec covers only the
Creative Pattern Library, and only a first proof of concept.** The inspiration library is out of
scope for now.

## Goal of this PoC

Prove that **one fixed design template can take a small set of content inputs and reliably produce
finished, ready-to-post images** — repeatedly, for different wording, without manual design work.

If this works, it validates the core idea of the whole creative engine: design once, fill with
content forever.

## What we are building

A tiny tool with a simple web form. You fill in the content for a Wineskin product ad, hit generate
once, and get back a small set of finished image variations you could post or lightly tweak.

### The one template (PoC)

**Minimal product showcase** — the product photo is the hero, with supporting text:

- Product image (the hero)
- Headline
- Sub-headline / offer (e.g. "Starting at ₹899", "WELCOME10")
- Call to action (e.g. "Shop Now")
- Brand logo and brand colours applied

### The web form

- Fields for: headline(s), sub-headline/offer, CTA text.
- **Product image: uploaded from your computer each time.**
- A way to enter **2–3 headline/offer variations** in the one form.
- **One submit → a set**: hitting generate once produces all the variations together and shows them
  on a single results page where you can view and download them.

### The output

- Finished image file(s) at a standard social size (portrait, 1080 × 1350).
- **A few content variations** from the single submission — same template and product, different
  wording — shown together so you can compare and pick.

### Brand assets

- **The user will provide real Wineskin assets**: logo, brand colours (hex), font files, and at
  least one product photo. These are dropped into the project so the output looks genuine rather
  than placeholder.

## What success looks like

You upload a Wineskin wallet photo, type a couple of headline/offer variations, hit generate, and
get back a handful of polished portrait images that you'd actually be willing to post (or only
lightly tweak). Text fits inside the design, nothing overflows, and the logo and brand colours are
correctly applied.

## Explicitly out of scope (for now)

- The visual inspiration / Pinterest-scouting replacement library.
- AI copywriting, AI design-pattern selection, or any agent deciding the design.
- More than one template.
- Large batch generation (dozens of variations), automatic scoring/rejection of bad renders.
- Multiple output sizes (square / story) — portrait only for the PoC.
- Multi-client onboarding and configuration — Wineskin only.
- Approval workflow, scheduling, social publishing, n8n integration.

## Open assumptions to confirm during build

- A single portrait size (1080 × 1350) is enough to prove the concept; other sizes come later.
- "A few variations" means roughly 2–3 per submission, not more.
- Uploaded product photos are reasonable quality and roughly the expected shape; heavy image
  cleanup (background removal, etc.) is not part of the PoC.

## Suggested next steps after the PoC succeeds

1. Add more templates (bold typography, product benefits).
2. Add more output sizes from the same input.
3. Introduce brand configuration so a second client can be added without code changes.
4. Only then consider the inspiration library and any AI assistance.
