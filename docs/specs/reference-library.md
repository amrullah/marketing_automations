# Spec: Reference Library — Onboarding Page and Picking a Saved Reference

Status: Built · Date: 2026-12-19 · Follows: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 3) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md) · Architecture: [ADR 0007](../adrs/0007-reference-library.md)

## Why

The owner scouts reference ads by hand (Pinterest, stock sites and so on). Today a reference image
can only be uploaded while starting one template, and it can't be found again. One good reference
can produce many templates (different styles, different clients' needs), so the owner has to dig the
image up and upload it again each time.

This is the manual version of the parked visual inspiration library. The automated version stays
parked because Meta's Ad Library does not surface creatives good enough to learn from. Scouting by
hand continues. This task only gives those hand-picked references a place to live and makes them
reusable.

Goals:

- Keep scouted references in one place instead of re-uploading them.
- Start a template from a saved reference in a few clicks.
- Remember where a reference came from and what has been made from it.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser. New templates are
built **3–5 times a week**. References are added in batches whenever the owner scouts, and picked
every time a template starts from a reference.

## Key decisions

- **A new "References" page** sits next to Generate, Template Builder and Brand Kits.
- **One shared library.** References are brand-neutral inspiration, not tied to any client, matching
  the existing rule that templates are brand-neutral.
- **Each reference records:**
  - the image (required);
  - a **name** (required, so it is recognisable in the picker);
  - a **source link** (optional, e.g. the Pinterest URL);
  - **tags** (optional, free-form, e.g. saas, lifestyle, furniture);
  - a **free-text note** (optional).
- **Upload several images at once.** Scouting produces batches. Each image becomes its own
  reference and the owner then names and fills in the details for each.
- **Rename and edit** the name, source link, tags and note at any time.
- **Retire instead of delete.** A retired reference is kept but no longer offered when starting a
  template from a reference. It stays visible on the References page (marked as retired) and can be
  restored. References are never deleted in v1.
- **See what came from it.** Each reference shows the templates that were started from it.
- **Template Builder only picks, never loses.** "From a reference ad" shows the saved references to
  choose from. The owner can also upload a new image right there; it is **automatically added to the
  library**, so every reference used is saved.
- **Tags are recorded and shown, and can narrow the list** (a simple filter by tag on the References
  page and in the picker). Free-text search across references stays out (see Out of scope).
- **References are inspiration only**, as before: the template takes layout, composition and mood,
  and does not copy the ad.
- **One reference image per upload, max ~5 MB**, automatically shrunk before any AI sees it, as in
  the existing spec. A batch applies the same limit per image.

## Flow

**Adding references**

1. The owner opens the References page and chooses one or several images.
2. Each image appears in the library. The owner gives each one a name and optionally a source link,
   tags and a note.
3. The reference is now available in Template Builder.

**Starting a template from a reference**

1. In Template Builder the owner chooses "From a reference ad".
2. The saved references appear as thumbnails with their names (retired ones are not shown). The
   owner can narrow by tag.
3. The owner picks one, or uploads a new image, which is saved to the library first.
4. The template starts as today (the owner picks a style and the first draft is made).
5. When the template is saved, the reference lists it under "templates made from this reference".

**Managing references**

1. On the References page the owner sees all references, with name, thumbnail, tags and the number
   of templates made from each.
2. Opening one shows its source link, note and the templates made from it.
3. The owner can edit its details, retire it, or restore a retired one.

## Requirements

**References page**

- Lists every reference, newest first, with thumbnail, name, tags and template count. Retired ones
  are shown but marked, and can be hidden from the view.
- Multi-image upload with per-image validation: unsupported or oversized images are rejected
  individually and clearly, without losing the rest of the batch.
- Edit name, source link, tags and note. A name is required; the rest are optional.
- Tags are free-form. Tags used before are offered as suggestions so the same tag is not typed in
  several spellings.
- Retire and restore. Retiring never affects templates already made from the reference.
- A reference's detail view lists the templates started from it, each leading to that template.

**Picking in Template Builder**

- "From a reference ad" shows saved, non-retired references as thumbnails with names, filterable by
  tag.
- Uploading a new image from there creates a library entry. The owner is asked for a name, which is
  required before continuing.
- With no saved references, the option behaves as an upload with a pointer to the References page.
- The chosen reference is linked to the template that results from it.

**Templates and existing data**

- Templates already saved with a reference image keep it. Whether those images are added to the
  library is for architecture to settle (see open questions); at minimum, existing templates keep
  working unchanged.
- Retiring a reference does not change or hide any template made from it.

## Settled while drafting the architecture

- **Existing templates are not added to the library.** They keep their images and open unchanged;
  their "made from this reference" lists start empty. Re-uploading one of those images puts it in
  the library.
- **A duplicate of a template inherits its reference**, so it appears in that reference's list.
- **The same image uploaded twice is detected** (exact copy) and the existing reference is reused,
  with a message. Resized or re-saved versions count as different images.
- **Every uploaded image gets a default name** from its file name, which the owner can change at
  once or later. The name stays required.
- **"Templates made from this reference"** lists templates saved at least once; retired templates
  stay listed and are marked.
- **Up to 20 images per selection**; no limit on library size in v1.

## Out of scope

- Automated scouting or the Ad Library inspiration library (parked).
- Free-text search across references; browsing is by list and tag filter only.
- Deleting references.
- Tying references to a brand, or sharing them with clients.
- Annotating regions of a reference or extracting colours and fonts from it.
- Suggesting references automatically for a style or a brand.
- Changing how a template is drafted from a reference (layout, mood, style choice).
- Other image sources (URLs fetched by the tool, browser extensions, Pinterest import).

## Acceptance criteria

- The owner can open a References page from the main navigation, next to Generate, Template Builder
  and Brand Kits.
- Selecting several images uploads them all as separate references; an invalid image is rejected
  with a message and the others still upload.
- Every reference has a required name and optional source link, tags and note, and all can be edited
  later.
- Tags used before are offered as suggestions, and the list can be filtered by tag.
- In Template Builder, "From a reference ad" shows saved references with names and thumbnails, and
  picking one starts a template from it.
- Uploading a new image in Template Builder adds it to the library, with a name, and starts a
  template from it.
- A retired reference no longer appears in the Template Builder picker, still appears on the
  References page marked as retired, and can be restored.
- Retiring a reference leaves its templates untouched.
- One reference can start several templates, and its detail view lists all of them.
- Templates saved before this change open and generate exactly as before.

## Success looks like

- A scouted reference is uploaded once and reused for every template made from it.
- The owner can find "that tech ad I saved last month" by name or tag, instead of re-scouting.
- Starting a template from a reference takes a few clicks, with no file hunting.

## Open questions for architecture

- How are reference images stored today (kept with the template), and how does a shared library
  entry relate to that? Should existing templates' reference images be migrated into the library, or
  left as they are?
- How is the link between a template and its reference stored, so "templates made from this
  reference" stays right when templates are duplicated, renamed, retired or edited?
- What happens to the link when a template is duplicated from another template, or when a template is
  later restarted from a different reference?
- How is the same image uploaded twice detected, if at all?
- Where do thumbnails come from, and what are sensible limits on the library's size and on batch
  size?
- Where do tag suggestions come from, and how are near-duplicate tags (case, spacing) handled?
- How does batch upload fit the existing image size limit and the automatic shrinking before AI use?
