# ADR 0010: Image Cleanup — Crop in the Browser, Background Removal on the Backend

- Status: Accepted
- Date: 2026-12-21
- Related spec: [image-cleanup](../specs/image-cleanup.md)
- Builds on: [ADR 0002](0002-template-builder-architecture.md) (#10 costs, #11 Preact + htm, no build step),
  [ADR 0003](0003-brand-kit-extraction-architecture.md) (#2 brand revisions, #7 logo),
  [ADR 0004](0004-undo-and-edit-history.md) (#5 draft revisions),
  [ADR 0007](0007-reference-library.md) (#4 files and duplicates, #6 upload flow)

## Context

The spec asks for one cleanup view, offered at every image upload: crop, then remove the background,
with undo, cancel and a preview before the image is used.

What the code looks like today:

- Most upload places send the file to the server as soon as it is selected. Logo, product photo and
  reference files are never deleted or overwritten. Uploading the original first would therefore
  break the spec's "only the cleaned image is kept".
- The brand-colour crop only draws a box and sends coordinates. It has no move or resize handles and
  produces no image, so it is not a base for this feature.
- There is no modal dialog in the app yet, and no numpy or model runtime in the dependencies.
- Limits differ by place: logos 2 MB and 4000 px, all other images 5 MB. Accepted types are JPEG, PNG
  and WEBP, plus SVG for logos.
- Routes are synchronous and run in FastAPI's thread pool. AI calls of up to a minute already block
  behind a busy label.

### What we tested

We ran four local methods on the owner's Mac (Apple M4, 16 GB, CPU only) with 3 stored logos flattened
onto white as JPEG, and 4 real product photos (2 on white, 2 held in a hand on a wooden table).

| Method | Logos on white | Products on white | Product held in a hand | Time | Peak memory |
|---|---|---|---|---|---|
| rembg + BiRefNet-lite | Clean | Clean | Hand removed, small sliver left on one | ~5 s | 5.5–10 GB |
| withoutbg (open weights) | Clean, slightly lighter edges | Clean | Hand removed | ~4.5 s | 7.6 GB |
| rembg + ISNet | Clean | Holes in one of two | Hand or fingers kept, holes in one product | 0.7 s | 3.1 GB |
| Plain-colour removal (Pillow, numpy) | Patchy on a light beige logo | Good, slight shadow left | Unusable | < 0.2 s | 0.6 GB |

The sample is small, and the logos were flattened by us rather than supplied by clients with a white
box. nobg was not tested, because that would have sent client images to an outside service.

### Product decisions settled while drafting this ADR

The spec has been updated to match.

- **The owner can choose the method** (decision 4). The spec said background removal has no settings.
- **The second method sends the image to an outside service** (decision 5).
- **SVG logos skip the cleanup view** (decision 8).
- **Several reference images are stepped through one by one**, with "Skip all" (decision 8).
- **Cleaned images are at most 1600 px on the long edge** (decision 7).

## Decisions

### 1. The crop tool is Cropper.js v2

We decided to vendor the single-file ES module build of Cropper.js 2.3.1 (MIT, 51 KB minified) in
`static/vendor/`, wrapped in one Preact component.

- The view opens with the image and no crop box. Pressing **Crop** shows the box with its handles, and
  the buttons become **Apply crop** and **Cancel crop**.
- The box is free-form. Our code keeps it inside the image, using the pattern in the library's own
  documentation, and refuses a crop below the minimum size.
- The crop is cut from the image at its full resolution, not at the size shown on screen. Zoom keeps it
  accurate on large images.

- **Why:** Draw, move, resize, zoom and touch come ready-made. It is the library's current line, and one
  file fits our setup without a build step.
- **Rejected:** Cropper.js v1. It can keep the box inside the image by itself, but it is the older line
  and needs a separate CSS file.
- **Rejected:** Our own Preact component. No dependency, but handles, zoom and touch would be ours to
  write and test.
- **Rejected:** Showing the box as soon as the view opens. It saves a click when cropping, but gets in the
  way when no crop is needed.

### 2. Crop, undo and cancel happen in the browser, and nothing is stored until the owner accepts

We decided that the cleanup view holds the original file and the result of each step in browser memory.

- **Undo** returns to the previous step. **Cancel** drops all steps and shows the
  original again, which can still be used as is. Closing the view uploads nothing.
- **Use this image** passes one `File` to the upload function that each place already has. The upload
  endpoints and their checks do not change.
- The original of a cleaned image is never sent to storage, so there is nothing to clean up.
- Replacing an image follows the existing history rules. Older brand revisions keep their old logo
  ([ADR 0003 #2](0003-brand-kit-extraction-architecture.md)), changing a creative's photo is one draft
  revision ([ADR 0004 #5](0004-undo-and-edit-history.md)), and runs keep their own copy of the photo.
- The browser applies the photo's EXIF rotation when it loads the image, so what the owner crops is what
  they see.

- **Why:** Crop and undo are instant, and the backend stays free of sessions and temporary files. This
  holds even though background removal runs on the backend.
- **Rejected:** Cropping on the backend from coordinates. The server would have to hold the original
  between steps and delete it later, and every undo would be a round trip.
- **Rejected:** Previewing in the browser and applying everything on the backend at the end. It avoids
  re-encoding in the browser, but needs a list of steps replayed in the right order.
- **Accepted trade-off:** Closing the page during cleanup loses the work.

### 3. Background removal is a stateless backend call

We decided to add a `cleanup/` package and two routes:

- `POST /api/images/remove-background`: multipart `image` and `method`. Returns a transparent PNG. It
  stores nothing.
- `GET /api/images/removers`: the methods, their labels, and whether each is available.

Rules for every method:

- Methods implement one small `BackgroundRemover` protocol. They are injected through `create_app`, as
  the AI backend is, so tests can use a fake.
- The backend validates the image with the existing `check_image`, then checks for transparency. An
  image that already has a transparent background is reported as such, and no method runs.
- Errors come back as plain messages. The view keeps the image as it was before the step.
- The browser sends the current image at no more than 1600 px (decision 7).

- **Why:** The best results in our test came from a model with an MIT licence that runs on the owner's
  machine, so client images stay local and there is no fee.
- **Rejected:** Running in the browser. The libraries we found have terms that do not suit us:
  `bg-remove-sdk` uses RMBG-1.4, whose own licence restricts commercial use, `@imgly/background-removal`
  is AGPL, and `rembg-webgpu` requires a visible credit in the UI. We did not test their quality.
- **Rejected:** An external service as the main method. Client images would leave the machine for every
  cleanup, with quotas or a fee per image.

### 4. Two methods, chosen in the cleanup view

We decided to put a dropdown next to **Remove background**, for good:

| Label | Method |
|---|---|
| Main (backend) | rembg with BiRefNet-lite, the default |
| Secondary (external API) | nobg (`api.nobg.akshit.io`) |

- The owner can try one method, undo, and try the other on the same image.
- The tool never switches method by itself. A failure of the main method shows a message, and the owner
  decides whether to send the image to the outside service.
- The dropdown always starts on Main. The choice is not remembered.

- **Why:** The owner wants a backup for when the local model fails or gives a poor result, and can
  compare both on real images.
- **Rejected:** Removing the dropdown after a trial, or showing the second method only after a failure.
  A poor result is not a failure, so the owner would have no second try.
- **Rejected:** A choice on the Settings page. Comparing two methods on one image would mean switching
  pages.
- **Rejected:** Running every method side by side. It takes longer and needs more UI.
- **Rejected:** withoutbg. Its results were about as good as BiRefNet-lite, but the model is about 1.5 GB
  and Meta's DINOv3 licence applies to part of it.
- **Rejected:** ISNet and plain-colour removal, because of the damage seen in our test. clipx was not
  tested. It uses the older U2Net model and needs PyTorch.

### 5. The secondary method is called by the backend

We decided that the backend, not the browser, calls nobg, with `httpx` as a new runtime dependency.

- The request contains the image and the output format only. The file name is replaced with a generic
  one, so no client or product name is sent.
- The dropdown shows a short note when this method is selected: the image is sent to an outside service.
- The service allows 5 requests a minute and 20 a day per IP address, and has a monthly cap shared by all
  its users. Failed attempts count. We do not retry. Each limit gets its own message, such as "The daily
  limit is used up. Try again tomorrow or use Main."

- **Why:** Both methods share one route, one set of errors and one place to test.
- **Accepted risk:** This is a free service run by a third party on Cloudflare. It can change, run out or
  disappear without notice. It says it does not store images, which we cannot check. We accept this
  because it is a backup that runs only when the owner picks it.

### 6. The local model is loaded per use, one at a time, and installed by a command

We decided:

- Each removal loads the model, runs it and releases it. A lock makes a second request wait.
- ONNX Runtime's memory arena is turned off. In our test this cut the memory held after a run from
  5.9 GB to 1.2 GB with the model still loaded.
- A setup command downloads the model (224 MB) once, as with Playwright's browser. Until then the main
  method is listed as unavailable, with the command to run. A removal never starts a download.
- The code always names `birefnet-general-lite`. **rembg's default model is now RMBG-2.0, which is
  licensed for non-commercial use only**, so calling rembg without a model name is not allowed. A test
  checks this.

- **Why:** Loading takes about 0.5 s, so keeping the model in memory gains little, while a run needs
  5.5–10 GB on a 16 GB machine that also starts Chromium.
- **Rejected:** Keeping the model loaded. It holds memory all the time to save half a second.
- **Rejected:** A separate process per use. It returns all memory and isolates crashes, but adds start-up
  time and code. It is the fallback if memory is a problem in use.
- **Rejected:** Downloading on first use (a long, unexplained first wait) or at app start (slower start,
  and special handling when offline).
- **Accepted trade-off:** rembg brings numpy, scipy and ONNX Runtime, the first heavy dependencies here.
  [ADR 0003 #3](0003-brand-kit-extraction-architecture.md) avoided them for colour extraction. Here there
  is no light alternative that works.

### 7. Cleaned images are PNG or JPEG, at most 1600 px

We decided that a cleaned image is saved as PNG if it has transparency and as JPEG if not, with the long
edge at most 1600 px. If the file is still over the limit for its upload place, the view reduces the size
in steps until it fits.

An image used as is stays untouched, byte for byte.

- **Why:** Creatives are 1080 px wide, so 1600 px is enough. Cut-outs stayed under 2 MB in our test. An
  uncropped 2000 px photo as PNG reached the 5 MB limit, while the same photo as JPEG was 0.84 MB.
- **Rejected:** 2000 px. Cut-outs reached 2.7 MB, and the live preview embeds the whole image on every
  refresh.
- **Rejected:** WebP. The files are much smaller, but not every browser can save it, so a fallback would
  be needed.
- **Accepted trade-off:** Cropping after background removal works on the reduced image, so a tight crop
  keeps more detail when it is done first.

### 8. One shared view, used by every upload place

We decided to build one component in `static/common/`, shown in a native `<dialog>`. It takes a file and
options (whether background removal is offered, the size limit, the preview backgrounds) and returns the
file to upload, or nothing if the owner closes the view.

| Upload place | Crop | Remove background | Preview backgrounds |
|---|---|---|---|
| Brand logo (add and edit) | Yes | Yes | Checkerboard, brand colours |
| Product photo on Generate | Yes | Yes | Checkerboard, light, dark |
| Template Builder sample | Yes | Yes | Checkerboard, light, dark |
| Reference library, "From a reference Ad" | Yes | No | None |

- **Several references at once:** the view opens for each file in turn, with "2 of 8" and a **Skip all**
  button that uploads the remaining files as they are.
  Closing the view on one file leaves that file out (listed as "Not added") and moves on to the next.
- **A file the browser cannot open** skips the view and is uploaded as is, so the server's own error
  message is shown.
- **SVG logos** skip the view and upload as today.
- **The colour-extraction image** keeps its own crop and does not use this view.
- **Template Builder samples** get a new file name per upload. Today a second upload of the same file type
  keeps the same address, so the preview would go on showing the old image.
- File inputs are cleared after each selection, so the same file can be chosen again after a cancel.
- A cropped reference counts as a new image in the library's duplicate check
  ([ADR 0007 #4](0007-reference-library.md)), because its content differs from the original.

- **Why:** One implementation and one thing to learn. `<dialog>` handles focus and the Escape key without
  a library.
- **Rejected:** Opening the view for single references only, or a Crop button per file. The owner prefers
  to go through every file.
- **Rejected:** Converting SVG logos to PNG. They would lose their sharpness, and most need no cleanup.

### 9. Costs: nothing to log

Both methods are free to use, so nothing is shown or logged, as the spec allows. A paid method would need
a per-use price in `prices.toml` and an entry in the cost log, which count tokens only today.

### 10. Testing

- **Unit and API tests** use a fake remover: the transparency check, errors, an unavailable model, the
  lock, and the fixed model name.
- **nobg tests** use a fake HTTP transport and cover each limit and error. No automated test calls the real
  service.
- **Browser tests** cover crop, undo, cancel, use as is, step-through with Skip all, SVG skip, and that
  background removal is not offered for references.
- **Real model tests** get a new `local_model` marker and are excluded by default, like `live`. They cost
  nothing, but need the model and several GB of memory.

## Consequences

- **Positive:**
  - Logos and product photos on plain backgrounds can be fixed inside the tool in seconds.
  - Client images stay on the machine unless the owner picks the external method.
  - Upload endpoints, storage and history need almost no change.
  - Another method can be added behind the same protocol.
- **Negative:**
  - A removal takes about 5 s and briefly uses 5.5–10 GB of memory. Other apps may slow down.
  - Installing the project adds about 400 MB of packages, a 224 MB model and one more setup step.
  - The secondary method can stop working at any time, and it needs upkeep if its API changes.
  - Adding many references at once takes longer unless the owner presses Skip all.
  - There is one more third-party file to keep up to date.
- **Deferred:**
  - Edge clean-up, brush or strength controls for background removal.
  - Cleaning SVG logos that have a built-in background.
  - A paid high-quality method, with its cost logging.
  - Using the Mac's GPU to speed up the local model.

## Open points

Still open after the build:

- **Real white-box logos:** check the main method on 5–10 logos that clients actually sent. This is an
  acceptance criterion, and our test logos were flattened by us.
- **Edge colour:** if a light rim shows on dark brand colours, try rembg's colour decontamination option.
- **nobg quality:** unknown until the owner tries it. The service was not called during the build, and its
  own documentation says output quality has not been validated. If it is no better than the main method, reconsider
  keeping it.
- **.JPEG logo rejection:** we could not reproduce it. Ordinary JPEG files pass. Files over 2 MB, wider
  than 4000 px, or in the multi-picture format some phones produce are rejected. The separate bug fix needs
  a file that failed. Files the logo check rejects today can also be rescued by the cleanup view when the
  browser can open them, since the result is a new, smaller file.

Settled during the build:

- **Memory:** measured on 4 stored images in one process (2 logos put on white, 2 product photos). Each took
  about 6 s and peaked at about 7 GB. About 1 GB stays held after a run and does not grow with more runs, so
  the separate process (decision 6) was not needed.
- **Minimum crop size:** 32 px per side of the source image, or the full side if the image is smaller.
- **What counts as already transparent:** at least 5% of the pixels are clear. Below that (rounded corners,
  a stray pixel) the image still has a background, and is put on white before a method sees it.
- **Keys while the view is open:** Cmd/Ctrl+Z undoes a step in the view, not in the page behind it.
- **Template Builder samples** are named by content, so an identical image keeps its address.
