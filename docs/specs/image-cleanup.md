# Spec: Image Cleanup (Crop and Background Removal)

Status: Built · Date: 2026-12-21 · Follows: [2026-12-17-critique-and-usability.md](../brainstormings/2026-12-17-critique-and-usability.md) (Task 5) · Extends [template-builder-and-brand-kit.md](template-builder-and-brand-kit.md), [reference-library.md](reference-library.md) · Architecture: [ADR 0010](../adrs/0010-image-cleanup.md)

## Why

Clients send logos and product photos in whatever state they have. About **50% of client logos arrive
without a transparent background**, and product photos often have the same problem: a logo on a white
box, or a wallet held in a hand on a wooden table. Today the owner has to fix these in another tool
before uploading, or live with a box around the logo on every creative. Logos in a .JPEG file can't
even be uploaded (a separate bug fix, not part of this task).

Logos and product photos need the same two steps: **crop** to the part that matters, then **remove the
background**. This is one feature used wherever an image is uploaded, so it is built once.

The earlier [Template Builder & Brand Kit spec](template-builder-and-brand-kit.md) left background
removal out of scope. This spec lifts that exclusion for logos and product photos.

Goals:

- Turn a client's logo or product photo into a usable image without leaving the tool.
- Keep the owner in control: see the result before it is used, and drop it if it isn't good.
- Use one tool in every place an image is uploaded, so there is one thing to learn.

## Who uses it

The agency owner, and possibly a non-technical assistant, on a desktop browser. Logos are cleaned when a
brand is set up or edited, a few times per new client (**two clients** so far). Product photos come with
creatives: **10–15 creatives a week**, so cleanup of a photo is a regular, not occasional, need. Clients
never use it.

## Key decisions

- **One cleanup tool, offered at every image upload.** That covers brand logos (add and edit), product
  photos on Generate, sample product images in Template Builder, and reference images (onboarding and
  "From a reference Ad").
- **Two steps, both optional: crop, then remove background.** The owner can do either, both, or neither.
  Uploading an image and using it as is remains the default; cleanup is never forced.
- **Crop is free-form.** The owner drags a box to any rectangle or square. No fixed ratios in v1.
- **Background removal is a single "Remove background" action with a choice of two methods.** "Main
  (backend)" runs on the owner's machine and is the default. "Secondary (external API)" is a backup that
  sends the image to an outside service, and the view says so. The tool never switches by itself. There
  are no other settings in v1. *(Settled in [ADR 0010](../adrs/0010-image-cleanup.md).)* It is meant for
  simple cases (a logo on a plain box, a product on a plain or lightly textured background). How well it
  copes with busy backgrounds is not promised (see Open questions).
- **Background removal is offered only for logos and product photos.** For reference images, crop is
  offered but background removal is not, since a reference ad is a whole picture, not a subject to cut
  out. *(Decided while writing this spec, as the reading of "everywhere an image is uploaded". Correct
  it if reference images should also have background removal.)*
- **The owner sees the result before it is used.** The result is shown over a checkerboard and over a
  realistic background, so leftover edges and halos are visible. The realistic background is the
  brand's own colours for a logo, and a light and a dark background for a product photo.
- **Accept or revert, nothing in between.** The owner can undo each step while working, and can cancel
  to go back to the original upload with nothing changed. There is no brush or strength control in v1.
- **The cleaned image replaces the original.** Once the owner accepts, only the cleaned image is kept.
  To redo it, the owner uploads the original file again. This is a deliberate simplification.
- **Removing hands, objects or people from a photo is not part of this.** It needs a different kind of
  AI (parked in the brainstorm). If a photo has a hand in it, the owner needs a better photo.
- **SVG logos skip the cleanup view** and upload as they do today. *(Settled in ADR 0010.)*
- **The tool does not change a template's "cut-out or photo" setting.** That choice stays with the
  template. Cleanup only makes it possible to supply a cut-out when the template wants one.

## Flow

**Cleaning an image (the same everywhere)**

1. The owner uploads an image where they normally would (logo in Brand Kit, product photo on Generate,
   and so on).
2. The cleanup view opens with the image. The owner can skip straight to using it as is.
3. **Crop (optional):** the owner drags a box over the part to keep and applies it.
4. **Remove background (optional, logos and product photos):** the owner presses "Remove background".
   The tool shows the result over a checkerboard and over the realistic backgrounds.
5. The owner is happy, so they press **Use this image**; or they undo a step, change the crop and try
   again; or they **cancel** to go back to the original.
6. The cleaned image is used in place of the upload: it becomes the brand's logo, the creative's product
   photo, and so on.

**Editing later**

1. The owner opens a brand, creative or template that already has a cleaned image.
2. They can upload a new file and clean it. The previous image is replaced as with any upload.
   (There is no "re-open the original", because the original was not kept.)

## Requirements

**Cleanup view**

- Opens whenever an image is uploaded at any of the places listed above, and can be skipped in one
  click.
- Shows the image large enough to crop accurately, with the result of each step visible straight away.
- **Crop:** drag to draw, move and resize the box; any rectangle or square; apply or cancel. The cropped
  area is what is kept.
- **Remove background** (logos and product photos only): one action, with a dropdown for the method
  (main or secondary) and a visible "working" state, and
  the result shown over a checkerboard and over the realistic backgrounds. A result with a transparent
  background is kept as transparent.
- **Undo each step** (crop, background removal) while in the cleanup view.
- **Use this image** keeps the cleaned image. **Cancel** discards all changes and keeps the original
  upload.
- Crop and background removal can be done in either order and repeated before accepting.

**Where it applies**

- **Brand Kit (add and edit a brand):** the uploaded logo gets crop and background removal. The brand's
  live preview shows the cleaned logo.
- **Generate:** the product photo for a creative gets crop and background removal. The live preview shows
  the cleaned photo.
- **Template Builder:** a sample product image uploaded to try a template gets crop and background
  removal.
- **Reference images** (Reference library onboarding, and "From a reference Ad" when uploading new): crop
  only. When several files are added at once, the view opens for each in turn, with "Skip all" to upload
  the rest as they are.
- The brand-colour extraction image keeps its own existing crop, which only chooses where colours are
  read from. It is unchanged and does not use this tool.

**Problems and edge cases**

- If background removal can't be done (error, unreadable image), the owner sees a plain message, keeps
  the image as it was before that step, and can carry on or use the image as is.
- If the image already has a transparent background, the tool says so after "Remove background" and
  changes nothing, rather than producing a worse result.
- If the result is mostly empty (the subject was removed too), the owner sees it in the preview and can
  undo the step or cancel. The tool does not judge quality for them.
- A crop must keep a minimum size, so an accidental tiny crop is not applied.
- The existing upload rules still apply (single image, about 5 MB, existing accepted file types).
  Fixing the .JPEG rejection is a separate bug fix.
- A cleaned image should come out no larger in size than the upload limit allows, so downstream steps
  (preview, generation) behave as before. Its long edge is at most 1600 px.
- If the secondary method's daily, per-minute or monthly limit is used up, the owner sees which limit it is
  and can use the main method.

**Cost**

- If background removal costs money per use, it follows the existing cost rules: visible, calculated by
  the tool from the owner's price list, and logged ([Template Builder & Brand Kit spec](template-builder-and-brand-kit.md),
  cost observability). If it is free to run, nothing is shown.

## Out of scope

- Removing hands, objects or people from photos, or any AI-based editing of what is in the picture
  (parked).
- A touch-up brush, erase/restore, or an adjustable strength for background removal.
- Fixed crop ratios or presets (square, 4:5 and so on).
- Rotating, resizing, colour-correcting or otherwise retouching images.
- Keeping the original image or re-opening it later for a re-crop or redo.
- Detecting automatically that a logo or photo "needs" cleaning, or cleaning without the owner asking.
- Bulk cleanup of many images at once.
- Background removal for reference ads or for the brand-colour extraction image.
- Replacing a background with a colour, scene or another image.
- Light and dark versions of a logo.
- Fixing .JPEG logo rejection (a direct bug fix, outside this cycle's tasks).

## Acceptance criteria

- On the Brand Kit add and edit pages, an uploaded logo can be cropped to any rectangle or square, and
  its background removed, before saving the brand. The brand preview shows the cleaned logo.
- On Generate, the product photo for a creative can be cropped and have its background removed, and the
  live preview shows the result.
- In Template Builder, a sample product image can be cropped and have its background removed.
- A reference image can be cropped when added to the reference library or chosen in Template Builder, and
  "Remove background" is not offered for it.
- The result of background removal is shown over a checkerboard and a realistic background before the
  owner accepts it.
- The owner can undo crop and background removal, and cancel to return to the original upload with
  nothing changed.
- After the owner accepts, the original is no longer kept; only the cleaned image is.
- Using an image as is, with no cleanup, still takes no extra steps beyond skipping the view.
- A logo or product photo on a plain background (such as a logo on a white box) comes out with a clean
  transparent background when checked on real client files.
- An error in background removal leaves the image as it was and shows a clear message.
- The owner can choose the main or secondary method, and is told that the secondary one sends the image to
  an outside service. It is never used unless the owner picks it.
- An SVG logo uploads without opening the cleanup view.
- When several reference images are added at once, each can be cropped in turn, or the rest skipped.
- An image that is already transparent is reported as such and left alone.
- A cleaned logo is usable in creatives for the brand without a visible box or halo on the brand's
  background colour.
- If background removal has a per-use cost, it appears in cost logging with the existing rules.
- Existing brands, templates, creatives and past generation runs are unaffected.

## Success looks like

- The owner no longer opens another tool to crop or cut out a client's logo, which is about half of all
  logos.
- A product photo on a plain background is ready for a creative in under a minute from upload.
- The owner can tell at a glance whether a cut-out is good enough, and it is clear what to do when it
  isn't (undo, recrop, or ask the client for a better file).

## Open questions for architecture

*Answered in [ADR 0010](../adrs/0010-image-cleanup.md). Still to check during the build: results on logos
that clients actually sent with a white box.*

- **Feasibility and quality of background removal:** can a simple approach (no AI, or a small local model,
  or a paid service) deliver clean results on plain backgrounds, and what happens on non-plain backgrounds
  such as wood or fabric? What should the tool say about its limits?
- **Cost and privacy:** does background removal run locally or call a service? If it calls a service, what
  does it cost per image, how is it recorded under the cost rules, and are client images leaving the
  machine acceptable?
- **Speed:** what is a reasonable time for "Remove background" on a typical logo or photo, and what
  should the owner see while it runs?
- **Output format:** how is transparency kept for the cleaned image, and how does this interact with the
  existing upload type and size rules?
- **Replace the original:** how does "cleaned image replaces the original" interact with brand versions
  (older brand versions can be viewed and restored and may still point to the older logo) and with
  [edit history and undo](../adrs/0004-undo-and-edit-history.md)?
- **Product photos on Generate:** is a cleaned photo stored with the creative draft only, or reusable for
  later creatives? Should a run record which image it used?
- **One shared tool:** how does the cleanup view fit the five upload places (Brand Kit, Generate,
  Template Builder samples, reference onboarding, "From a reference Ad") without five separate
  implementations?
- **Crop precision:** what is needed to keep the crop accurate on large images and on small screens?
