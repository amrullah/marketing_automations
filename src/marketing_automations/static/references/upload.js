import { html, useState } from "../vendor/htm-preact-standalone.module.js";
import { request } from "../builder/api.js";

export const MAX_FILES = 20;
const PARALLEL = 3;

// Uploads one request per image, a few at a time, so one bad image never stops the rest (ADR 0007 #6).
export function Upload({ onChanged }) {
  const [rows, setRows] = useState([]);

  async function start(e) {
    const files = [...e.target.files].slice(0, MAX_FILES);
    e.target.value = "";
    if (!files.length) return;
    const over = e.target.files.length > MAX_FILES;
    const initial = files.map((f) => ({ name: f.name, state: "waiting", text: "Waiting…" }));
    setRows(over ? [{ name: "", state: "error", text: `Only the first ${MAX_FILES} images were taken.` }, ...initial] : initial);
    const offset = over ? 1 : 0;
    const set = (i, patch) => setRows((r) => r.map((x, j) => (j === i + offset ? { ...x, ...patch } : x)));
    let next = 0;
    async function worker() {
      while (next < files.length) {
        const i = next++;
        set(i, { state: "busy", text: "Uploading…" });
        const fd = new FormData(); fd.append("file", files[i]);
        try {
          const out = await request("POST", "/api/references", fd);
          set(i, out.existing ? { state: "ok", text: `Already in the library as “${out.name}”` } : { state: "ok", text: "Added" });
        } catch (err) { set(i, { state: "error", text: err.message }); }
        onChanged();
      }
    }
    await Promise.all(Array.from({ length: Math.min(PARALLEL, files.length) }, worker));
  }

  return html`<div class="panel"><div class="row-head"><h2>Add references</h2>
      <label class="filebtn secondary">Choose images
        <input type="file" multiple hidden data-testid="ref-upload-input" accept="image/jpeg,image/png,image/webp" onChange=${start} /></label></div>
    <p class="hint">JPEG, PNG or WEBP, up to 5 MB each, up to ${MAX_FILES} at a time. Each image becomes its own reference; name it afterwards.</p>
    ${rows.length > 0 && html`<ul class="uploadlist" data-testid="ref-upload-results">
      ${rows.map((r) => html`<li class=${r.state === "error" ? "bad" : r.state === "ok" ? "ok" : ""}>${r.name} — ${r.text}</li>`)}</ul>`}
  </div>`;
}
