import { html, render, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { get, request } from "../builder/api.js";
import { CropArea } from "./cropper.js";
import { openPicture, cropPicture, encode, cleanedFile, isSvg } from "./cleanup-image.js";

export const IMAGE_LIMIT = 5 * 1024 * 1024, LOGO_LIMIT = 2 * 1024 * 1024;  // the server's upload limits
export const PHOTO_BACKGROUNDS = [{ label: "On light", color: "#F5F1EA" }, { label: "On dark", color: "#1E1E22" }];
export const SKIP_ALL = Symbol("skip all");
const MIN_CROP = 32;  // px per side of the source image

// How large the picture is shown: as large as fits, but a small logo is not blown up more than 4 times.
function shownSize(pic) {
  const k = Math.min((Math.min(innerWidth, 1040) - 96) / pic.width, Math.max(160, innerHeight * 0.5) / pic.height, 4);
  return [pic.width * k, pic.height * k];
}

const undoKey = (e) => (e.metaKey || e.ctrlKey) && !e.shiftKey && e.key.toLowerCase() === "z";

function Cleanup({ file, first, options, position, done }) {
  const { removeBackground = false, maxBytes = IMAGE_LIMIT, backgrounds = [] } = options;
  const [steps, setSteps] = useState([first]);        // every step's picture; the first is the upload itself
  const [cropping, setCropping] = useState(false);
  const [methods, setMethods] = useState([]);
  const [method, setMethod] = useState("");
  const [working, setWorking] = useState("");
  const [message, setMessage] = useState(null);       // { text, error }
  const dialog = useRef(null), box = useRef(null), closed = useRef(false), urls = useRef([]);
  const pic = steps[steps.length - 1];
  const chosen = methods.find((m) => m.key === method);
  const changed = steps.length > 1;

  const finish = (result) => { if (!closed.current) { closed.current = true; done(result); } };
  const add = (next) => { urls.current.push(next.url); if (!closed.current) setSteps((s) => [...s, next]); };
  const undo = () => { setMessage(null); setSteps((s) => (s.length > 1 ? s.slice(0, -1) : s)); };
  const act = async (label, fn) => {
    setMessage(null); setWorking(label);
    try { return await fn(); }
    catch (e) { setMessage({ text: e.message, error: e.detail?.code !== "already_transparent" }); }
    finally { setWorking(""); }
  };

  useEffect(() => {
    dialog.current.showModal();
    if (removeBackground) {
      get("/api/images/removers").then((m) => { setMethods(m); setMethod(m[0]?.key || ""); })
        .catch((e) => setMessage({ text: e.message, error: true }));
    }
    return () => urls.current.forEach((u) => URL.revokeObjectURL(u));
  }, []);

  // Keys belong to the view while it is open: the page behind has its own undo and arrow keys.
  const live = useRef({});
  live.current = { undo, idle: !working && !cropping };
  useEffect(() => {
    const onKey = (e) => {
      if (undoKey(e)) { e.preventDefault(); e.stopPropagation(); if (live.current.idle) live.current.undo(); }
      else if (!dialog.current?.contains(e.target)) e.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, []);

  const applyCrop = () => {
    const b = box.current && box.current();
    const min = (side) => Math.min(MIN_CROP, side);
    if (!b || b.width * pic.width < min(pic.width) - 0.5 || b.height * pic.height < min(pic.height) - 0.5) {
      return setMessage({ text: `That area is too small. Make the box at least ${MIN_CROP} × ${MIN_CROP} pixels of the image.`, error: true });
    }
    act("Cropping…", async () => { add(await cropPicture(pic, b)); setCropping(false); });
  };
  const removeIt = () => act("Removing the background… this can take several seconds.", async () => {
    const fd = new FormData();
    fd.append("image", await encode(pic, IMAGE_LIMIT), "image"); fd.append("method", method);
    add({ ...await openPicture(await request("POST", "/api/images/remove-background", fd)), cutOut: true });
  });
  const useIt = () => (changed ? act("Saving…", async () => finish(cleanedFile(await encode(pic, maxBytes), file.name))) : finish(file));
  const onCancelEvent = (e) => { e.preventDefault(); if (cropping) { setCropping(false); setMessage(null); } else finish(null); };  // Escape

  const [w, h] = shownSize(pic);
  const cutOut = steps.some((s) => s.cutOut);
  const note = chosen && (chosen.available ? chosen.note : chosen.reason);
  const busy = !!working;
  return html`<dialog ref=${dialog} class="cleanup" data-testid="cleanup-dialog" aria-label="Clean up image" onCancel=${onCancelEvent}
      onClose=${() => finish(null)} onKeyDown=${(e) => e.stopPropagation()}>
    <div class="row-head"><h2>Clean up image ${position && html`<small data-testid="cleanup-position">${position[0]} of ${position[1]}</small>`}</h2>
      <button type="button" class="link" data-testid="cleanup-close" title="Close without uploading this image" onClick=${() => finish(null)}>Close</button></div>
    <div class="cleanup-tools">
      ${cropping ? html`
          <button type="button" data-testid="cleanup-apply-crop" disabled=${busy} onClick=${applyCrop}>Apply crop</button>
          <button type="button" class="secondary" data-testid="cleanup-cancel-crop" disabled=${busy} onClick=${() => { setCropping(false); setMessage(null); }}>Cancel crop</button>
          <span class="hint">Drag the box or its edges, or draw a new one. Scroll to zoom.</span>`
        : html`
          <button type="button" class="secondary" data-testid="cleanup-crop" disabled=${busy} onClick=${() => { setCropping(true); setMessage(null); }}>Crop</button>
          ${removeBackground && html`<button type="button" class="secondary" data-testid="cleanup-remove" disabled=${busy || !chosen?.available} onClick=${removeIt}>Remove background</button>
            <select data-testid="cleanup-method" aria-label="Background removal method" disabled=${busy} value=${method} onChange=${(e) => { setMethod(e.target.value); setMessage(null); }}>
              ${methods.map((m) => html`<option value=${m.key}>${m.label}</option>`)}</select>`}
          <button type="button" class="secondary" data-testid="cleanup-undo" disabled=${busy || !changed} onClick=${undo}>Undo</button>`}
    </div>
    ${!cropping && note && html`<p class=${chosen.available ? "hint" : "warn"} data-testid="cleanup-note">${note}</p>`}
    ${working && html`<p class="busy" role="status" data-testid="cleanup-working">${working}</p>`}
    ${message && html`<p class=${message.error ? "error" : "busy"} role="alert" data-testid="cleanup-message">${message.text}</p>`}
    <div class="cleanup-stage checker" data-testid="cleanup-stage" style=${`width:${w}px;height:${h}px`}>
      ${cropping ? html`<${CropArea} url=${pic.url} width=${w} height=${h} box=${box} />`
        : html`<img data-testid="cleanup-image" data-width=${pic.width} data-height=${pic.height} src=${pic.url} alt="The image as it is now" />`}</div>
    ${!cropping && cutOut && html`<div class="cleanup-previews">
      ${[{ label: "Transparent" }, ...backgrounds].map((b) => html`<figure>
        <div class=${b.color ? "" : "checker"} data-testid="cleanup-preview" style=${b.color ? `background:${b.color}` : ""}><img src=${pic.url} alt="" /></div><figcaption>${b.label}</figcaption></figure>`)}</div>`}
    <div class="actions">
      ${position && html`<button type="button" class="secondary" data-testid="cleanup-skip-all" disabled=${busy} title="Upload this and the remaining images as they are" onClick=${() => finish(SKIP_ALL)}>Skip all</button>`}
      <button type="button" class="secondary" data-testid="cleanup-cancel" disabled=${busy || (!changed && !cropping)} title="Undo everything and go back to the original image"
        onClick=${() => { setSteps([first]); setCropping(false); setMessage(null); }}>Cancel changes</button>
      <button type="button" autofocus data-testid="cleanup-use" disabled=${busy || cropping} onClick=${useIt}>Use this image</button></div>
  </dialog>`;
}

// Opens the view for one file and resolves to the file to upload, or null when the owner closes the view.
// SVGs, and files the browser cannot open, come back untouched without the view (ADR 0010 #8).
// options: { removeBackground, maxBytes, backgrounds: [{ label, color }] }. With `position` ([2, 8]) it can also be SKIP_ALL.
export async function cleanUp(file, options = {}, position = null) {
  if (isSvg(file)) return file;
  let first;
  try { first = await openPicture(file); } catch { return file; }
  const host = document.createElement("div");
  document.body.append(host);
  try {
    return await new Promise((done) => render(html`<${Cleanup} file=${file} first=${first} options=${options} position=${position} done=${done} />`, host));
  } finally {
    render(null, host); host.remove(); URL.revokeObjectURL(first.url);
  }
}

// Goes through several files in turn; null stands for a file the owner left out.
export async function cleanUpAll(files, options = {}) {
  const out = [];
  for (const [i, file] of files.entries()) {
    const result = await cleanUp(file, options, files.length > 1 ? [i + 1, files.length] : null);
    if (result === SKIP_ALL) return [...out, ...files.slice(i)];
    out.push(result);
  }
  return out;
}

// For a file input's change event: takes the file and clears the input, so the same file can be chosen again.
export function takeFiles(e) {
  const files = [...e.target.files];
  e.target.value = "";
  return files;
}
