import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request, money } from "../builder/api.js";
import { pending } from "./state.js";

function NewBrand({ open }) {
  const [name, setName] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function create(e) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const fd = new FormData(); fd.append("name", name);
      if (file) fd.append("reference", file);
      const out = await request("POST", "/api/brands", fd);
      if (out.reference) pending.set(out.brand.id, out.reference);
      open(out.brand.id);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return html`<form class="panel" onSubmit=${create}>
    <h2>New brand</h2>
    <label>Client / brand name<input type="text" value=${name} maxlength="80" required onInput=${(e) => setName(e.target.value)} placeholder="e.g. Pinespin" /></label>
    <label>One image from the client: a past ad or a website screenshot (JPEG, PNG or WEBP, up to 5 MB)
      <input type="file" accept="image/jpeg,image/png,image/webp" onChange=${(e) => setFile(e.target.files[0] || null)} /></label>
    <p class="hint">Colours are pulled out of the image automatically (no AI, free). You can correct them on the next screen.</p>
    <button disabled=${busy || !name.trim()}>${busy ? "Reading the colours…" : "Create brand"}</button>
    ${error && html`<p class="error" role="alert">${error}</p>`}
  </form>`;
}

const STATUS = { active: ["Active", "green"], draft: ["Unfinished", "amber"], retired: ["Retired", "gray"] };

export function BrandList({ open }) {
  const [brands, setBrands] = useState([]);
  const [error, setError] = useState("");
  const load = () => get("/api/brands/all").then(setBrands).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);
  async function act(path, b) { try { await post(`/api/brands/${b.id}/${path}`); load(); } catch (e) { setError(e.message); } }
  async function importFile(e) {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { const b = await request("POST", "/api/brands/import", fd); open(b.id); } catch (err) { setError(err.message); }
  }
  return html`<main class="wide">
    <h1>Brand Kits <small>Each client's colours, fonts and logo. Templates take these when images are generated.</small></h1>
    ${error && html`<p class="error" role="alert">${error}</p>`}
    <${NewBrand} open=${open} />
    <section class="panel"><div class="row-head"><h2>Brands</h2>
      <label class="filebtn secondary">Import file<input type="file" accept=".zip" hidden onChange=${importFile} /></label></div>
      <table>
        <tr><th>Name</th><th>Status</th><th class="num">AI cost</th><th></th></tr>
        ${brands.map((b) => { const [label, tone] = STATUS[b.status]; return html`<tr class=${b.status === "retired" ? "dim" : ""}>
          <td><a href=${`#/b/${b.id}`}>${b.name}</a> <small class="hint">${b.id}</small></td>
          <td><span class=${`pill ${tone}`}>${label}</span></td>
          <td class="num">${money(b.cost_micro_usd)}</td>
          <td class="actions">
            <a href=${`#/b/${b.id}`}>${b.status === "draft" ? "Finish" : "Edit"}</a>
            ${b.current_revision_id && html`<a href=${`/api/brands/${b.id}/export`}>Export</a>`}
            ${b.status === "retired" ? html`<button class="link" onClick=${() => act("unretire", b)}>Restore</button>`
              : html`<button class="link" onClick=${() => act("retire", b)}>Retire</button>`}
          </td></tr>`; })}
      </table>
      <p class="hint">Unfinished brands were started but never saved; they are not offered when generating. Retired brands are hidden, never deleted.</p></section>
  </main>`;
}
