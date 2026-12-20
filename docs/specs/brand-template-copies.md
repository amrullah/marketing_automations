# Spec: Brand-Specific Template Copies

Status: Built · Date: 2026-12-20 · Follows: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 4) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md), [generate-page-preview-and-critique.md](generate-page-preview-and-critique.md) · Edit history: [ADR 0004](../adrs/0004-undo-and-edit-history.md) · Architecture: [ADR 0008](../adrs/0008-brand-template-copies.md)

## Why

Templates are brand-neutral and shared. When a client asks for a small change, such as "make the
headline font smaller", the owner has to change the shared template, which changes it for every other
client too. With two clients and about one such tweak a week this is manageable, but it will get worse
as clients are added.

A brand-specific copy lets the owner adapt a template for one client without touching the shared one.
This is a deliberate bet on growth: usage is low today, and the need is expected to rise with more
clients.

Goals:

- Apply a client's tweaks without changing the template other clients use.
- Find a brand's templates quickly on Generate once the brand is chosen.
- Know when a copy's base template has since changed, without copies being changed behind the owner's
  back.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser. Client tweaks arrive
about **once a week**, with **two clients** so far. Copies are used on Generate every time a creative
is made for that brand (10–15 creatives a week overall).

## Key decisions

- **A brand copy is a full, independent template that belongs to one brand.** It is made from a base
  template and then edited like any other template (Template Builder, drag and resize, AI changes,
  styles). It is not a list of overrides.
- **Only base templates can be copied.** A copy cannot be copied again. This keeps "has the base
  changed?" simple.
- **A brand can have several copies of the same base template.** The owner names each copy.
- **Created from two places:** Template Builder (on a base template) and Generate (when a brand and a
  base template are selected). Creating one opens the copy for editing.
- **Generate shows the brand's copies first,** in their own group, with the base templates below.
  Base templates remain available for that brand.
- **Base changes never alter a copy.** A copy shows a **note** when its base template has changed since
  the copy was made (or since the owner last dismissed the note).
  - The note appears wherever the copy is listed (Generate, Template Builder) and when it is opened.
  - The owner can **dismiss** it, which means "I've seen this version of the base". It returns if the
    base changes again.
  - Rejected: pulling base changes into a copy (parked, see the brainstorm).
- **A copy keeps working if its base is retired.** It is marked "base retired". Retiring a brand hides
  its copies along with the brand.
- **A copy can be promoted to a base template.** The result is a new brand-neutral template available
  to every brand. The original copy stays with its brand. Promoting is the owner's way to share a good
  client tweak.
- **Copies follow the existing template rules:** they can be edited, renamed, retired (hidden, never
  deleted) and have edit history with undo per ADR 0004. Each generation run records which version of
  the copy it used.
- **One-off tweaks per creative stay out** (parked). Copies cover the client-tweak need for now.

## Flow

**Making a copy**

1. The owner opens a base template in Template Builder, or selects a brand and a base template on
   Generate.
2. They choose "Make a copy for a brand" and pick the brand (pre-filled on Generate).
3. They name the copy (a default such as "<template> – <brand>" is offered).
4. The copy opens for editing. The owner makes the client's tweak and saves.

**Using a copy on Generate**

1. The owner selects a brand.
2. The template list shows that brand's copies first, then the base templates.
3. Picking a copy works like picking any template: its fields, live preview, instant checks and AI
   critique behave the same.
4. A copy whose base has changed shows the note, with a way to dismiss it.

**When the base changes**

1. The owner improves a base template and saves it.
2. Every copy made from it shows "Base template changed since this copy was made". Copies are not
   touched.
3. The owner can open the copy, compare with the base by eye, and decide to adjust, keep or dismiss.

## Requirements

**Creating and managing copies**

- Make a copy from a base template for a chosen brand, from Template Builder and from Generate.
- A copy shows which base template and which brand it belongs to, and links to the base.
- Several copies of one base for one brand are allowed; each has an owner-chosen name.
- Copies of copies are not offered.
- Edit, rename, retire and restore a copy, with edit history and undo as for other templates.
- Promote a copy to a base template: it needs a name, and appears as a normal brand-neutral template.
  The copy it came from is unchanged.

**Generate page**

- After a brand is selected, its (non-retired) copies are listed first in their own group, then base
  templates.
- With no brand selected, copies are not shown.
- A copy is marked as a copy (with its brand) so it can't be mistaken for a base template.
- Copies behave exactly like templates for preview, checks, critique and generation.

**"Base changed" note**

- Shown on a copy when its base has a newer saved version than the one the copy was made from, or the
  owner last dismissed.
- Visible in the Generate list, the Template Builder list and when the copy is opened.
- Dismissing it records the base version seen; a later base change shows it again.
- Retiring the base shows "base retired" instead of, or besides, the change note.

**Existing data**

- Existing templates stay as they are and are all base templates. Nothing is migrated.
- Retiring a brand hides its copies from Generate; restoring the brand restores them.

**Export, import and references** (settled in [ADR 0008](../adrs/0008-brand-template-copies.md))

- Exporting a copy as a template zip keeps its brand and base. Importing it recreates a copy when the
  brand and base exist; otherwise it imports as a base template, with a message.
- A copy inherits its base's reference-library link and counts in the reference's "made from this
  reference" list, as duplicates do.
- Duplicate is not offered on a copy; Promote takes its place.

## Out of scope

- Pulling or merging base-template changes into a copy (parked).
- One-off tweaks to a single creative on Generate (parked).
- Copying a copy, or sharing a copy between brands.
- A side-by-side comparison of a copy with its base (the owner compares by eye in v1).
- Per-brand limits for instant checks (parked).
- Automatic suggestions of which copies to make.
- Deleting copies.

## Acceptance criteria

- From Template Builder, the owner can make a copy of a base template for a chosen brand and edit it
  without changing the base.
- From Generate, with a brand and a base template selected, the owner can make a copy and land in
  editing it.
- After selecting a brand on Generate, that brand's copies appear first in their own group, marked as
  copies, with base templates below. Other brands' copies are not shown.
- A brand can have several copies of one base; a copy cannot be copied again.
- Saving a change to the base template adds the "base changed" note to each of its copies without
  altering them.
- Dismissing the note hides it until the base changes again.
- A copy whose base is retired still generates and is marked "base retired".
- Retiring a brand hides its copies on Generate.
- A copy can be promoted to a base template that appears for every brand; the original copy remains.
- Edits to a copy have undo/history as set out in ADR 0004.
- Existing templates and past generation runs are unaffected.

## Success looks like

- A client's "smaller headline" request is handled in a copy without a change to the shared template.
- The owner picks a brand on Generate and immediately sees that client's templates.
- The owner learns when a base improvement may be worth carrying into a copy, and nothing changes
  unexpectedly.

## Open questions for architecture

- How is a copy related to its base (which base version it was made from, and which it has "seen")?
  How does this interact with template versioning and edit history?
- How are "base changed" and "base retired" determined and surfaced efficiently in lists?
- How does a brand copy relate to the brand's versions (brand kits are versioned on every save)?
- What happens to a copy's link when its base is renamed, duplicated, exported or imported? Should
  copies be part of template and brand export/import?
- How does promoting a copy to a base template relate to the existing "duplicate" action, and does the
  new template keep any link to its origin?
- Should a copy inherit the base's reference-library link ([reference-library.md](reference-library.md))?
- Does the Generate preview, critique and run history need to know whether a template is a copy?
