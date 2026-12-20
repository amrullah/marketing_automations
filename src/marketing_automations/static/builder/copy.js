// Brand copies (ADR 0008): the "make a copy for a brand" dialog and the notes shown on copies.
import { html, useState } from "../vendor/htm-preact-standalone.module.js";
import { post } from "./api.js";

export function MakeCopy({ base, brands, brandId = "", onDone, onCancel }) {
  const [brand, setBrand] = useState(brandId);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const chosen = brands.find((b) => b.id === brand);
  const shown = name || (chosen ? `${base.name} – ${chosen.name}` : "");

  async function submit(e) {
    e.preventDefault();
    if (!brand) { setError("Pick a brand for the copy."); return; }
    setBusy(true); setError("");
    try {
      const out = await post(`/api/builder/templates/${base.id}/copy`, { brand_id: brand, name: shown });
      onDone(out.template.id);
    } catch (err) { setError(err.message); setBusy(false); }
  }

  return html`<form class="panel" data-testid="copy-dialog" onSubmit=${submit}>
    <h3>Make a copy of “${base.name}” for a brand</h3>
    <label>Brand<select data-testid="copy-brand" value=${brand} onChange=${(e) => setBrand(e.target.value)}>
      <option value="">Choose a brand…</option>${brands.map((b) => html`<option value=${b.id}>${b.name}</option>`)}</select></label>
    <label>Name<input type="text" data-testid="copy-name" value=${shown} onInput=${(e) => setName(e.target.value)} /></label>
    <p class="hint">The copy is yours to tweak for this brand. The shared template is not changed. Save the copy to use it on Generate.</p>
    <button data-testid="copy-confirm" disabled=${busy}>${busy ? "Making the copy…" : "Make copy"}</button>
    <button type="button" class="secondary" onClick=${onCancel}>Cancel</button>
    ${error && html`<p class="error" role="alert">${error}</p>`}
  </form>`;
}

// "Base retired" replaces the change note, as the spec allows.
export function BaseNote({ t, onDismiss }) {
  if (t.kind !== "copy") return null;
  if (t.base_retired) return html`<span class="pill gray" data-testid="base-retired">Base retired</span>`;
  if (!t.base_changed) return null;
  return html`<span class="pill amber" data-testid="base-changed">Base template changed since this copy was made
    ${onDismiss && html` <button class="link" data-testid="dismiss-note" onClick=${onDismiss}>Dismiss</button>`}</span>`;
}
