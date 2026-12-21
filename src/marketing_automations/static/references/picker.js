import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request } from "../builder/api.js";
import { cleanUp, takeFiles } from "../common/cleanup.js";
import { Grid, TagFilter } from "./grid.js";

// Choose a saved reference, or upload a new image (saved to the library first, with a required name).
export function ReferencePicker({ chosen, onChoose }) {
  const [items, setItems] = useState(null);
  const [tags, setTags] = useState([]);
  const [active, setActive] = useState([]);
  const [file, setFile] = useState(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => Promise.all([get("/api/references"), get("/api/references/tags")])
    .then(([l, t]) => { setItems(l); setTags(t); }).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const toggle = (t) => setActive(active.includes(t) ? active.filter((x) => x !== t) : [...active, t]);
  const shown = (items || []).filter((r) => active.every((t) => r.tags.includes(t)));

  async function choose(e) {
    const [picked] = takeFiles(e);
    const f = picked && await cleanUp(picked);  // crop only (ADR 0010 #8)
    if (!f) return;
    setFile(f);
    setName((n) => n || picked.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim());
  }

  async function add() {
    setError("");
    if (!file) return setError("Choose an image.");
    if (!name.trim()) return setError("Give the reference a name.");
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file); fd.append("name", name.trim());
      let ref = await request("POST", "/api/references", fd);
      if (ref.existing && ref.status === "retired") {
        if (!confirm(`This image is already in the library as “${ref.name}” (retired). Restore it and use it?`)) return;
        ref = await post(`/api/references/${ref.id}/restore`);
      }
      setFile(null); setName(""); await load(); onChoose(ref);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  return html`<div class="picker" data-testid="ref-picker">
    ${items === null ? html`<p>Loading…</p>` : items.length === 0
      ? html`<p class="hint">No saved references yet. Upload one below, or add several on the <a href="/references">References page</a>.</p>`
      : html`<${TagFilter} tags=${tags} active=${active} onToggle=${toggle} />
        <${Grid} items=${shown} selectedId=${chosen && chosen.id} onSelect=${onChoose} />
        ${shown.length === 0 && html`<p class="hint">No references with those tags.</p>`}`}
    <h3>Upload a new image</h3>
    <label>Image (JPEG, PNG or WEBP, up to 5 MB)
      <input type="file" data-testid="ref-new-file" accept="image/jpeg,image/png,image/webp" onChange=${choose} /></label>
    ${file && html`<p class="hint">Ready to add: ${file.name}</p>`}
    <label>Name<input type="text" data-testid="ref-new-name" value=${name} onInput=${(e) => setName(e.target.value)} /></label>
    <button type="button" class="secondary" disabled=${busy} data-testid="ref-new-add" onClick=${add}>${busy ? "Adding…" : "Add to library and use"}</button>
    ${error && html`<p class="error" role="alert">${error}</p>`}
  </div>`;
}
