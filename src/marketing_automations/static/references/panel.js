import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request } from "../builder/api.js";

export function Panel({ id, tagSuggestions, onChanged, onClose }) {
  const [ref, setRef] = useState(null);
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const load = () => get(`/api/references/${id}`).then((r) => {
    setRef(r); setForm({ name: r.name, source_url: r.source_url || "", note: r.note || "", tags: r.tags.join(", ") });
  }).catch((e) => setError(e.message));
  useEffect(() => { setRef(null); setError(""); setSaved(false); load(); }, [id]);
  if (!ref || !form) return html`<aside class="panel refpanel"><p class=${error ? "error" : ""}>${error || "Loading…"}</p></aside>`;

  const set = (k) => (e) => { setForm({ ...form, [k]: e.target.value }); setSaved(false); };
  async function save(e) {
    e.preventDefault(); setError("");
    try {
      await request("PATCH", `/api/references/${id}`, {
        name: form.name, source_url: form.source_url || null, note: form.note || null,
        tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean) });
      setSaved(true); await load(); onChanged();
    } catch (err) { setError(err.message); }
  }
  async function setStatus(path) {
    try { await post(`/api/references/${id}/${path}`); await load(); onChanged(); } catch (err) { setError(err.message); }
  }

  return html`<aside class="panel refpanel" data-testid="ref-panel">
    <div class="row-head"><h2>${ref.status === "retired" ? "Retired reference" : "Reference"}</h2>
      <button type="button" class="link" onClick=${onClose}>Close</button></div>
    <img class="big" src=${ref.image_url} alt=${ref.name} />
    <form onSubmit=${save}>
      <label>Name<input type="text" data-testid="ref-name-input" value=${form.name} onInput=${set("name")} /></label>
      <label>Source link (optional)<input type="url" value=${form.source_url} onInput=${set("source_url")} placeholder="https://…" /></label>
      ${ref.source_url && html`<p class="hint"><a href=${ref.source_url} target="_blank" rel="noopener noreferrer">Open the source ↗</a></p>`}
      <label>Tags (separated by commas)
        <input type="text" list="reftags" value=${form.tags} onInput=${set("tags")} placeholder="saas, lifestyle" /></label>
      <datalist id="reftags">${tagSuggestions.map((t) => html`<option value=${t.text}></option>`)}</datalist>
      <label>Note (optional)<textarea rows="3" value=${form.note} onInput=${set("note")}></textarea></label>
      <button>Save details</button> ${saved && html`<span class="hint">Saved</span>`}
    </form>
    <p>${ref.status === "retired"
      ? html`<button type="button" class="secondary" onClick=${() => setStatus("restore")}>Restore</button>`
      : html`<button type="button" class="secondary" onClick=${() => setStatus("retire")}>Retire</button>`}</p>
    <h3>Templates made from this reference</h3>
    ${ref.templates.length === 0 ? html`<p class="hint">None yet.</p>` : html`<ul data-testid="ref-templates">
      ${ref.templates.map((t) => html`<li><a href=${`/builder#/t/${t.id}`}>${t.name}</a>${t.brand_id ? " (copy)" : ""}${t.status === "retired" ? " (retired)" : ""}</li>`)}</ul>`}
    ${error && html`<p class="error" role="alert">${error}</p>`}
  </aside>`;
}
