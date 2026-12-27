import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request, costText, ApiError } from "./api.js";
import { ReferencePicker } from "../references/picker.js";
import { MakeCopy, BaseNote } from "./copy.js";

function NewTemplate({ meta, templates, onCreated }) {
  const [method, setMethod] = useState("prompt");
  const [style, setStyle] = useState("minimal_product");
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");
  const [ref, setRef] = useState(null);
  const [fromId, setFromId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function create(e) {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      const fd = new FormData();
      fd.append("style", style);
      if (name) fd.append("name", name);
      if (method === "prompt") fd.append("prompt", prompt);
      if (method === "reference") { if (!ref) throw new ApiError("Pick a reference, or upload a new image."); fd.append("reference_id", ref.id); fd.append("prompt", prompt); }
      if (method === "existing") { if (!fromId) throw new ApiError("Choose a template to copy."); fd.append("from_template_id", fromId); }
      const out = await request("POST", "/api/builder/templates", fd);
      onCreated(out.template.id);
    } catch (err) { setError(err.message + (err.detail?.violations ? "\n• " + err.detail.violations.join("\n• ") : "")); }
    finally { setBusy(false); }
  }

  return html`<form class="panel" onSubmit=${create}>
    <h2>New template</h2>
    <div class="tabs">
      ${[["prompt", "From a description"], ["reference", "From a reference ad"], ["existing", "From an existing template"]].map(([k, l]) =>
        html`<button type="button" class=${method === k ? "tab on" : "tab"} onClick=${() => setMethod(k)}>${l}</button>`)}
    </div>
    ${method !== "existing" && html`<label>Style
      <select value=${style} onChange=${(e) => setStyle(e.target.value)}>
        ${meta.styles.map((s) => html`<option value=${s.id}>${s.label}</option>`)}
      </select></label>`}
    ${method === "reference" && html`<${ReferencePicker} chosen=${ref} onChoose=${setRef} />
      <p class="hint" data-testid="ref-chosen">${ref ? html`Using “${ref.name}”.` : "Pick one, or upload a new image."} Used as inspiration for layout and mood, not copied exactly.</p>`}
    ${method !== "existing" && html`<label>${method === "prompt" ? "Describe the design" : "Anything to add? (optional)"}
      <textarea rows="3" value=${prompt} onInput=${(e) => setPrompt(e.target.value)}
        placeholder="e.g. A calm, premium look with the product centred and a soft shadow"></textarea></label>`}
    ${method === "existing" && html`<label>Template to copy
      <select value=${fromId} onChange=${(e) => setFromId(e.target.value)}>
        <option value="">Choose…</option>
        ${templates.map((t) => html`<option value=${t.id}>${t.name}</option>`)}
      </select></label>`}
    <label>Name (optional)<input type="text" value=${name} onInput=${(e) => setName(e.target.value)} /></label>
    ${method !== "existing" && !meta.ai_configured && html`<p class="error">The AI isn't set up (no key for the chosen model's provider, see <a href="/models">Models and prices</a>), so new designs can't be created. Copying works.</p>`}
    <button disabled=${busy}>${busy ? "Designing… this can take up to a minute" : method === "existing" ? "Copy" : "Create first draft"}</button>
    ${error && html`<p class="error" role="alert">${error}</p>`}
  </form>`;
}

function Costs() {
  const [c, setC] = useState(null);
  useEffect(() => { get("/api/builder/costs").then(setC).catch(() => {}); }, []);
  if (!c || (!c.per_month.length && !c.per_template.length && !(c.per_brand || []).length)) return null;
  const rows = (list) => list.map((t) => html`<tr><td>${t.name}</td><td>${t.calls} calls</td><td class="num">${costText(t)}</td></tr>`);
  return html`<section class="panel"><h2>AI cost</h2>
    <div class="two">
      <div><h3>By month</h3><table>${c.per_month.map((m) => html`<tr><td>${m.month}</td><td>${m.calls} calls</td><td class="num">${costText(m)}</td></tr>`)}</table></div>
      <div><h3>By template</h3><table>${rows(c.per_template)}</table>
        ${(c.per_brand || []).length > 0 && html`<h3>By brand</h3><table>${rows(c.per_brand)}</table>`}</div>
    </div>
    <p class="hint">Calculated from your approved prices on the <a href="/models">Models and prices</a> screen, never by the AI. Abandoned sessions are included.</p></section>`;
}

export function List({ meta, open }) {
  const [templates, setTemplates] = useState([]);
  const [error, setError] = useState("");
  const [copying, setCopying] = useState(null);
  const load = () => get("/api/builder/templates").then(setTemplates).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function act(path, t) { try { await post(`/api/builder/templates/${t.id}/${path}`); load(); } catch (e) { setError(e.message); } }
  async function duplicate(t) {
    const fd = new FormData(); fd.append("from_template_id", t.id);
    try { await request("POST", "/api/builder/templates", fd); load(); } catch (e) { setError(e.message); }
  }
  async function importFile(e) {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { const t = await request("POST", "/api/builder/import", fd); open(t.id); } catch (err) { setError(err.message); }
  }
  async function promote(t) {
    const n = prompt("Name for the new shared template", t.name.replace(/ – .*$/, "")); if (!n || !n.trim()) return;
    try { const o = await post(`/api/builder/templates/${t.id}/promote`, { name: n }); open(o.template.id); } catch (e) { setError(e.message); }
  }
  const dismiss = (t) => act("dismiss-base-note", t);
  const bases = templates.filter((t) => t.kind !== "copy");
  const byBrand = {};
  templates.filter((t) => t.kind === "copy").forEach((t) => { (byBrand[t.brand_name || t.brand_id] ||= []).push(t); });
  const row = (t) => { const [label, tone] = badge(t); const copy = t.kind === "copy"; return html`<tr class=${t.status === "retired" ? "dim" : ""} data-testid=${copy ? "copy-row" : "template-row"}>
          <td><a href=${`#/t/${t.id}`}>${t.name}</a>${copy && html` <span class="hint">of ${t.base_name}</span> <${BaseNote} t=${t} onDismiss=${() => dismiss(t)} />`}</td>
          <td><span class=${`pill ${tone}`}>${label}</span></td>
          <td class="num">${costText(t)}</td>
          <td class="actions">
            <a href=${`#/t/${t.id}`}>Edit</a>
            ${copy ? html`<button class="link" onClick=${() => promote(t)}>Promote</button>`
              : html`<button class="link" onClick=${() => duplicate(t)}>Duplicate</button>
                ${t.status === "active" && html`<button class="link" data-testid="row-make-copy" onClick=${() => setCopying(t)}>Make a copy for a brand</button>`}`}
            <a href=${`/api/builder/templates/${t.id}/export`}>Export</a>
            ${t.status === "retired" ? html`<button class="link" onClick=${() => act("unretire", t)}>Restore</button>`
              : html`<button class="link" onClick=${() => act("retire", t)}>Retire</button>`}
          </td></tr>`; };
  const badge = (t) => t.status === "retired" ? ["Retired", "gray"] : t.status === "draft" ? ["Draft – not in generate form", "amber"]
    : t.has_unpublished_changes ? ["Saved · unsaved changes", "amber"] : ["Saved", "green"];

  return html`<main class="wide">
    <h1>Template Builder <small>Create and tweak reusable templates. No code needed.</small></h1>
    ${error && html`<p class="error" role="alert">${error}</p>`}
    <${NewTemplate} meta=${meta} templates=${bases} onCreated=${open} />
    <section class="panel"><div class="row-head"><h2>Templates</h2>
      <label class="filebtn secondary">Import file<input type="file" accept=".zip" hidden onChange=${importFile} /></label></div>
      <table class="templates">
        <tr><th>Name</th><th>Status</th><th class="num">AI cost</th><th></th></tr>
        ${bases.map(row)}
      </table></section>
    ${copying && html`<${MakeCopy} base=${copying} brands=${meta.brands} onDone=${open} onCancel=${() => setCopying(null)} />`}
    ${Object.keys(byBrand).length > 0 && html`<section class="panel" data-testid="brand-copies"><h2>Brand copies</h2>
      ${Object.entries(byBrand).map(([brand, list]) => html`<h3>${brand}</h3><table class="templates">${list.map(row)}</table>`)}</section>`}
    <${Costs} />
  </main>`;
}
