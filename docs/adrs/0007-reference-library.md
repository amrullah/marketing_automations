# ADR 0007: Reference Library — Storage, Linking and Upload

- Status: Accepted
- Date: 2026-12-19
- Related spec: [reference-library.md](../specs/reference-library.md)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#8 storage, media paths,
  migrations; #11 Preact + htm),
  [ADR 0003](0003-brand-kit-extraction-architecture.md) (#8 page pattern, write-once media)

## Context
The spec adds a shared, brand-neutral library of scouted reference ads and lets Template Builder pick
from it. What exists today (found by reading the code):
- **A reference belongs to one template.** It is uploaded in the create call
  (`api/builder.py`, multipart field `reference`), checked by `check_image` (5 MB; JPEG, PNG, WEBP),
  shrunk by `shrink` (1024 px long edge, PNG), and saved under `templates/<id>/` as `reference.<ext>`
  and `reference_small.png`. `templates.reference_image_uri` and `reference_thumb_uri` store those
  URIs (the "thumb" is the shrunk AI copy). Names are fixed, nothing is hashed, and no library
  table exists.
- **The reference is used once**, in the first AI draft. `edit()` and `suggest()` never send it, and
  nothing re-drafts a template from another reference.
- **Duplicate does not copy the reference.** `TemplateRepo.duplicate` creates the new template from
  the head revision only.
- **Export/import** puts the original into the zip and re-saves it on import.
- **Brand kits already have a write-once, content-hashed media pattern** (`brand/media.py`) and a
  page pattern (`brands.html` + `static/brands/*.js`, hard-coded nav in each HTML file).
- **Migrations** are ordered SQL scripts tracked by `PRAGMA user_version`; the current version is
  0005. `/media/` serves only an allowlist of first path segments (`_PUBLIC_MEDIA`).

### Product decisions settled while drafting this ADR
These refine the spec and are recorded in it:
- **Existing templates are not added to the library.** Their images stay where they are, and they
  have no link to a reference.
- **A duplicate of a template inherits its reference link**, so "templates made from this reference"
  includes variants.
- **The same image uploaded twice is detected** (exact bytes). The existing reference is reused
  instead of creating a second one.
- **Each uploaded image gets a default name** (its cleaned file name) that the owner can change at
  once or later. The name is required, so every upload is valid from the start.
- **"Templates made from this reference"** lists templates that have been saved at least once
  (they have a published revision). Retired templates stay listed and are marked. Abandoned drafts
  are not listed.

## Decisions

### 1. Data model: a reference table, `reference_id` on templates, shared files
We decided to add migration `0006_reference_library.sql` with:
- **`reference_ads`**: `id`, `name` (required), `source_url` (nullable), `note` (nullable),
  `status` (`active | retired`), `content_hash` (sha256 hex of the uploaded bytes, **unique**),
  `image_uri` (original), `ai_uri` (shrunk 1024 px copy the AI sees), `thumb_uri` (~320 px grid
  thumbnail), `created_at`, `updated_at`. The table is not called `references`, which is an SQL
  keyword.
- **`reference_tags`** and **`reference_ad_tags`** (decision 5).
- **`templates.reference_id`**: nullable foreign key to `reference_ads(id)`. A reference can start
  many templates; a template has at most one reference.

A template started from a library reference sets its existing `reference_image_uri` to the
reference's `image_uri` and `reference_thumb_uri` to its `ai_uri`. No file is copied. The columns,
`template_io` export and import, and the builder's state API keep working unchanged. A template
imported from a zip stays unlinked (it brings its own files under `templates/<id>/`).

- **Why:** library files are written once and never deleted (no delete in v1), so sharing them is
  safe, and nothing that reads the old columns has to change. This is the smallest change that makes
  one image reusable.
- **Rejected:**
  - *Each template keeps its own copy of the files* (a second copy of every image per template, to
    protect against a deletion we do not offer).
  - *Dropping the template reference columns* (it forces rework of export/import and old templates
    for a cleaner model that the owner would never see).
- **Trade-off:** an image used by many templates is one file referenced from many rows. If library
  deletion is ever added, it must check these references first (deferred).

### 2. Existing templates: left as they are
We decided **not** to backfill. Templates created before this change keep their images under
`templates/<id>/` and have `reference_id = NULL`. They open and generate exactly as before. An owner
who wants one of those images in the library uploads it again (decision 4 catches it if it is already
there).

- **Why:** a backfill needs a Python step at startup (migrations are SQL-only) and would create
  entries with machine-made names. The owner chose not to carry old references over.
- **Rejected:** *one-time backfill at startup* (more effort and risk for entries the owner would have
  to rename).
- **Accepted risk:** older references cannot be found in the library until re-uploaded, and the
  "made from this reference" lists start empty.

### 3. Link rules: one id, inherited by duplicates
- The link is **`templates.reference_id`**, set once when the template is created from a reference.
  The reference's name, tags or status never change the link, because it is an id.
  **Rename, retire and edit** of a template or a reference leave it untouched.
- **Duplicate inherits** `reference_id` and the two reference URIs (`TemplateRepo.duplicate` is
  changed to pass them to `create`). A duplicate of an unlinked template stays unlinked.
- **Restarting a template from a different reference does not exist** today (`set_reference` runs
  only at create and import). We do not add it. If it is ever added, it replaces `reference_id`.
- **"Made from this reference"** is a query: templates with `reference_id = X` and a non-null
  `published_revision_id`, newest first, with retired templates included and marked. The count on the
  grid uses the same query. Drafts that were never saved are not counted.
- **Retiring a reference** sets `status = 'retired'`. It is filtered out of the picker's list, and the
  create call rejects a retired `reference_id` (409). Templates made from it are not touched.

- **Why:** an id-only link survives every template operation with no extra bookkeeping, and the list
  is derived, so it cannot drift.
- **Rejected:** *duplicates do not inherit* (the list would undercount what really came from the
  reference).

### 4. Files, duplicates, thumbnails and limits
- **Layout:** `references/<id>/original.<ext>`, `references/<id>/ai.png`,
  `references/<id>/thumb.jpg`, all media-relative URIs per ADR 0002 #8. `references` is added to
  `_PUBLIC_MEDIA`. Files are written after the row exists and the row is removed if writing fails (as
  template creation does today). Nothing is deleted.
- **Validation and shrinking reuse the existing code:** `check_image` (5 MB, JPEG/PNG/WEBP,
  Pillow `verify`) and `shrink` (1024 px PNG) from `ai/images.py`. A new function makes the **~320 px
  JPEG thumbnail** at upload. The AI never sees the original, and a template created from a library
  reference sends the stored `ai.png`.
- **Duplicate detection:** the sha256 of the uploaded bytes is stored in `content_hash` with a unique
  index. Uploading the same bytes again returns the existing reference (HTTP 200 with
  `existing: true`) and creates nothing. The References page tells the owner "already in the library
  as *name*". Template Builder uses the existing reference. Only **exact** copies are detected;
  re-saved or resized versions are separate references.
- **Limits:** 5 MB per image (as today). The page accepts **up to 20 files per selection** and sends
  them a few at a time (decision 6). There is **no cap on library size** in v1.

- **Why:** a folder per id is readable and fits the existing media rules. The thumbnail keeps a grid of
  hundreds fast. The hash check stops the clutter that batch scouting would cause.
- **Rejected:**
  - *Content-addressed names like brand kits* (the names carry no meaning, and the hash is already
    in the table for dedupe).
  - *Reusing the 1024 px copy as the thumbnail* (a grid of 50+ images of about 1 MB each is slow).
  - *Allowing a second copy after a warning* and *no detection* (they allow the clutter dedupe
    exists to prevent, and the first adds a non-unique index and a choice on every upload).
  - *A soft library cap* and *50 per selection* (limits the owner is unlikely to need, or longer
    queues and more errors to read at once).

### 5. Tags: a tag table and a bridge table
- **`reference_tags`**: `id` (primary key), `text` (**unique**).
- **`reference_ad_tags`**: `reference_id`, `tag_id` (primary key on both, cascading from the
  reference).
- **Normalisation on write**, in one function the whole API uses: lowercase, trim, collapse runs of
  whitespace to one space. Tags that are empty afterwards are dropped, and repeats within one edit
  are merged. "SaaS", " saas " and "saas" are one tag.
- **Editing** sends the complete tag list for the reference. The server replaces its rows in the
  bridge table and creates any new `reference_tags` rows.
- **Suggestions** come from `GET /api/references/tags`, which returns tags used by at least one
  reference, with counts, most used first. **The tag filter** is `?tag=` on the list endpoint. A tag
  row that no reference uses any more is simply never listed.

- **Why:** this follows the owner's choice of a normalised tag table. It keeps the spelling in one
  place, makes counts and filters plain SQL, and leaves room to rename or merge tags later.
- **Rejected:** *a JSON array column on the reference* (filtering and suggestions would be done
  in the browser, and renaming a tag would mean rewriting every row).

### 6. API and upload flow
A new router `api/references.py` (`build_references_router`, wired in `create_app`) with a
repository `storage/references.py`:

| Method and path | Purpose |
|---|---|
| `GET /api/references?tag=&include_retired=` | List, newest first, with thumbnail URL, name, tags, status and template count. Retired ones are included only when asked. |
| `POST /api/references` | Upload **one** image (multipart: `file`, optional `name`). Default name is the cleaned file name. 201 for a new reference, 200 with `existing: true` for a duplicate, 413 / 415 / 422 with a clear message for an oversized, unsupported or corrupt image. |
| `GET /api/references/{id}` | Detail: all fields, tags, and the templates made from it (id, name, status), each leading to the template in the builder. |
| `PATCH /api/references/{id}` | Edit `name` (non-empty), `source_url`, `note`, `tags`. |
| `POST /api/references/{id}/retire`, `.../restore` | Change status. |
| `GET /api/references/tags` | Tag suggestions with counts. |

- **Batch upload is one request per image.** The page sends the selected files a few at a time
  (three in parallel). Each image gets its own result and error, shown in a per-file list with
  progress, so a bad image never affects the rest of the batch (spec). The server has no notion of a
  batch.
- **Template Builder create takes `reference_id` only.** The existing `reference` file field is
  removed from `POST /api/builder/templates`; the create call loads the stored `ai.png` (already
  checked and shrunk), sends it to the AI as today, and sets `reference_id`. Uploading a new image in
  the builder first calls `POST /api/references` with the name the owner entered (required before
  continuing), then creates the template from the returned id. Every reference used is therefore in
  the library.
- **Source link:** only `http` and `https` URLs are accepted. The page shows it as a link
  (`target="_blank"`, `rel="noopener noreferrer"`). The tool never fetches it (spec: out of scope).
- **AI cost:** none added. Library operations make no AI calls, and template creation still makes
  the same single first-draft call, with the same image.

- **Why:** one request per image gives per-image errors and progress for free and avoids a large
  multipart request. A single create path with an id keeps the library complete by construction.
- **Rejected:**
  - *One multipart request with many files* (one big request, no progress, and a failure or retry
    touches the whole batch).
  - *Create accepts a file or an id* (two code paths, and the name still has to travel with the
    file).

### 7. Frontend and testing
- **Page:** `static/references.html`, `static/references.css` and `static/references/{app,state,
  grid,panel,upload}.js`, following the Brand Kits layout (Preact + htm, no build step). The page route
  `/references` is added in `api/app.py`. The page has an upload area (multi-select, per-file result
  list), a tag filter, a "show retired" toggle, and a grid of cards (thumbnail, name, tags, template
  count, retired mark).
- **Detail view:** a **side panel on the same page** beside the grid, as the Brand Kits editor works.
  It shows the edit form (name, source link, tags with suggestions, note), retire or restore, and the
  list of templates made from the reference, each linking to its template in the builder. There is no
  per-reference URL.
- **Navigation:** a "References" link is added to the hard-coded nav in each page's HTML, next to
  Generate, Template Builder and Brand Kits.
- **Picker:** in `static/builder/list.js`, "From a reference ad" opens a grid of saved, non-retired
  references with a tag filter, plus "Upload a new image", which asks for a name before continuing.
  With no saved references it shows the upload with a pointer to the References page.
- **Tests** follow the existing flat layout and fixtures (`settings`, `client`, `FakeBackend`); no
  test calls the real AI:
  - `test_references_repo.py`: create, hash uniqueness, tag normalisation and replacement,
    retire/restore, template list rule (published only, retired templates included).
  - `test_references_api.py`: upload valid, oversized (413), unsupported and corrupt images;
    duplicate returns the existing reference; each image in a loop is independent; list filters
    (tag, retired); edit validation (empty name, bad URL scheme); `/media/references/...` served.
  - `test_builder_api.py` additions: create from `reference_id` sends the stored `ai.png` to the fake
    backend; a retired reference is rejected; duplicate inherits the link; a template without a
    reference still works; old templates open unchanged.
  - One migration test: 0005 to 0006 on a database with existing templates leaves them intact.

- **Why:** the same page and test patterns as the rest of the app mean no new technique to learn or
  maintain. A side panel needs no new routes.
- **Rejected:** *a separate URL per reference* (more routes and navigation state, while the spec
  only needs links from a reference to its templates).

## Consequences

- **Positive:**
  - A scouted image is uploaded once and reused; its templates are listed from a single link.
  - No new AI spend, and the first-draft prompt and image handling are unchanged.
  - Existing export/import, the state API and old templates keep working with no data migration.
  - Exact duplicate uploads cannot create clutter, even across batches.
- **Negative:**
  - Existing templates' references are not in the library (decision 2), so their "made from" lists
    start empty and old images must be re-uploaded to be reused.
  - Removing the `reference` file field from the create endpoint is a breaking API change. The
    builder's own create tests post that field today; they must be updated to upload to the library
    first. **Per CLAUDE.md, those existing tests are not changed during the build without the
    owner's explicit approval**, so the build must ask first.
  - Only exact duplicates are caught; a re-saved or resized copy of an image becomes a second
    reference.
  - Shared, never-deleted files mean library disk use only grows (small at this scale).
- **Deferred:**
  - Deleting references (needs a check of every template that shares the files).
  - Backfilling old templates' references into the library.
  - Re-drafting a template from a different reference.
  - Free-text search, renaming or merging tags, and a library size cap.
  - Near-duplicate (perceptual) image detection.

## Open points to settle during build
- **Uploading in the builder an image that matches a *retired* reference.** The upload returns the
  existing reference with `status: retired`. Suggested: the builder asks "restore this reference and
  use it?" and restores it on yes.
- **Tag limits.** Suggested: at most 10 tags per reference and 30 characters per tag.
- **Several tags in the filter.** Suggested: the tags combine with AND, and the UI is chips that can
  be toggled.
- **Default name rule.** Suggested: file name without extension, `_` and `-` turned into spaces,
  trimmed, at most 80 characters, and "Untitled reference" when nothing is left.
- **The existing nav test** (`tests/test_credentials_and_nav.py`) may assert the exact set of nav
  links. If so, extending it needs the owner's approval.

## Build notes (2026-12-19)
- **Correction to the Negative consequence above:** no existing builder API test posted the `reference`
  field, so removing it from `POST /api/builder/templates` needed no change to existing tests. The service
  keeps its `reference` bytes parameter (used by `test_builder_service.py`); the API only passes
  `library_reference`.
- **Settled as suggested:** a retired match found by a builder upload asks "restore and use it?" (picker
  confirm); at most 10 tags of 30 characters; several tag filters combine with AND, done in the browser
  on the loaded list; the default-name rule is as above. The nav test did not assert exact links, so
  it needed no change.
- **Added during build:** `UnsupportedImage` (subclass of `InvalidImage`) so an unsupported format returns
  415 and a corrupt file 422. Duplicating an older, unlinked template now also copies its two reference
  URIs (the files stay in `templates/<id>/`), and it stays unlinked.
- **Not automated:** the visual look of the References page and the picker (checked only through
  Playwright behaviour tests).
