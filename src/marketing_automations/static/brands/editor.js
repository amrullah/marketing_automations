import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request, costText, when } from "../builder/api.js";
import { cleanUp, takeFiles, LOGO_LIMIT } from "../common/cleanup.js";
import { pending } from "./state.js";
import { ReferenceImage } from "./image.js";
import { ColorRoles, Swatches, LABEL } from "./colors.js";
import { FontPanel } from "./fonts.js";

const DEFAULT_COLORS = { primary: "#1F3A5F", secondary: "#E4ECF5", accent: "#E4572E", background: "#FFFFFF", text: "#1B1B1F", overrides: {} };
const SOURCE = { create: "Created", edit: "Edited", restore: "Restored", import: "Imported", seed: "Starter brand" };
const TOOLS = [["pick", "Pick a colour", "Click the image to use that colour for the selected role"],
  ["crop", "Mark colour area", "Draw a box to pull colours from that part only (e.g. leave out a product photo)"],
  ["textcrop", "Mark text area", "Draw a box around the lettering; only that part is sent to “Suggest a font”"]];

const copy = (x) => JSON.parse(JSON.stringify(x));

function formFrom(brand, rev) {
  return {
    name: brand.name,
    colors: rev ? copy(rev.colors) : copy(DEFAULT_COLORS),
    fonts: rev ? { heading: rev.fonts.heading || null, body: rev.fonts.body || null } : { heading: null, body: null },
    logo_uri: rev?.logo_uri || null, logo_url: rev?.logo_url || null,
    reference_uri: rev?.reference_uri || null, reference_url: rev?.reference_url || null,
    crop: rev?.crop || null, font_crop: rev?.font_crop || null, note: "",
  };
}

// Server-compiled preview of one saved template with the unsaved brand values (visual only, no fit check).
function Preview({ meta, form }) {
  const [tid, setTid] = useState(meta.templates[0]?.id || "");
  const [doc, setDoc] = useState("");
  const [err, setErr] = useState("");
  const timer = useRef(null);
  const brand = { colors: form.colors, fonts: form.fonts, logo_uri: form.logo_uri };
  useEffect(() => {
    if (!tid) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {   // debounced ~150 ms, as in the builder
      try { setDoc(await request("POST", "/api/brands/preview", { template_id: tid, brand })); setErr(""); }
      catch (e) { setErr(e.message); }
    }, 150);
    return () => clearTimeout(timer.current);
  }, [tid, JSON.stringify(brand)]);
  const width = 400, k = width / 1080;
  return html`<div class="panel preview"><div class="row-head"><h3>Preview</h3>
      ${meta.templates.length > 0 && html`<label class="inline">Template <select value=${tid} onChange=${(e) => setTid(e.target.value)}>
        ${meta.templates.map((t) => html`<option value=${t.id}>${t.name}</option>`)}</select></label>`}</div>
    ${!meta.templates.length ? html`<p class="hint">Save a template in the Template Builder to preview this brand on it.</p>`
      : err ? html`<p class="error">${err}</p>`
      : html`<div class="frame" style=${`width:${width}px;height:${1350 * k}px`}><iframe sandbox="allow-scripts" srcdoc=${doc} title="Brand preview"
          style=${`width:1080px;height:1350px;transform:scale(${k});transform-origin:0 0`}></iframe></div>`}
    <p class="hint">Uses sample text. A brand font that is much wider than the template's own can still make text overflow when images are generated; check long text here.</p>
  </div>`;
}

function Logo({ form, resolved, busy, onUpload, removed }) {
  const c = resolved?.colors || {};
  const spots = [["background", "On the background"], ["primary", "On the primary colour"]].map(([r, label]) => ({ label, color: c[r] || form.colors[r] }));
  const choose = async (e) => {
    const [picked] = takeFiles(e);
    const file = picked && await cleanUp(picked, { removeBackground: true, maxBytes: LOGO_LIMIT, backgrounds: spots });
    if (file) onUpload(file);
  };
  return html`<div class="panel"><h3>Logo <small>required · SVG, PNG, WEBP or JPEG</small></h3>
    <input type="file" accept=".svg,image/svg+xml,image/png,image/webp,image/jpeg" data-testid="logo-input" disabled=${busy} onChange=${choose} />
    ${removed?.length > 0 && html`<p class="warn">Removed from the SVG for safety: ${removed.join(", ")}. Check the logo still looks right.</p>`}
    ${form.logo_url ? html`<div class="logos">
      ${spots.map(({ label, color }) => html`<figure>
        <div class="on" style=${`background:${color}`}><img src=${form.logo_url} alt="Logo" /></div><figcaption>${label}</figcaption></figure>`)}
    </div><p class="hint">One logo per brand. It should be easy to see on the brand's own background.</p>`
      : html`<p class="hint">Upload the logo as its own file (it can't be cut out of the reference image).</p>`}
  </div>`;
}

function History({ st, busy, onRestore }) {
  if (!st.history.length) return null;
  return html`<div class="panel"><h3>History <small>every save is a version; restoring one adds a new version</small></h3>
    <ol class="history">${st.history.map((r) => html`<li class=${r.id === st.current?.id ? "current" : ""}>
      <span class="mini">${["primary", "secondary", "accent", "background", "text"].map((k) => html`<i style=${`background:${r.colors[k]}`}></i>`)}</span>
      ${" "}${SOURCE[r.source] || r.source} <small>${when(r.created_at)}${r.id === st.current?.id ? " · in use" : ""}</small>
      ${r.id !== st.current?.id && html` <button class="link" disabled=${busy} onClick=${() => onRestore(r.id)}>Restore</button>`}
      ${r.note && html`<div class="note">${r.note}</div>`}</li>`)}</ol></div>`;
}

export function BrandEditor({ bid, meta }) {
  const [st, setSt] = useState(null);
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState("");          // JSON of the form as last loaded/saved, for "unsaved changes"
  const [extraction, setExtraction] = useState(null);
  const [newSuggestion, setNewSuggestion] = useState(false);
  const [roleSrc, setRoleSrc] = useState({});
  const [sel, setSel] = useState("primary");
  const [tool, setTool] = useState("pick");
  const [picked, setPicked] = useState([]);
  const [resolved, setResolved] = useState(null);
  const [suggestions, setSuggestions] = useState(null);
  const [lastCost, setLastCost] = useState(null);
  const [cost, setCost] = useState(0);
  const [removed, setRemoved] = useState([]);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const apply = (s) => {
    setSt(s); setCost(costText(s.brand));
    const f = formFrom(s.brand, s.current);
    setForm(f); setSaved(JSON.stringify(f)); setExtraction(s.current?.extraction || null); setRoleSrc({});
    return f;
  };
  const applyRoles = (ex) => {
    setForm((f) => { const colors = { ...f.colors }; for (const r of meta.core_roles) colors[r] = ex.roles[r].hex; return { ...f, colors }; });
    setRoleSrc(Object.fromEntries(meta.core_roles.map((r) => [r, ex.roles[r].source])));
    setNewSuggestion(false);
  };
  const useReference = (ref, applyNow) => {
    setForm((f) => ({ ...f, reference_uri: ref.uri, reference_url: ref.url, crop: null, font_crop: null }));
    setExtraction(ref.extraction); setPicked([]);
    if (applyNow) applyRoles(ref.extraction); else setNewSuggestion(true);
  };

  useEffect(() => {
    get(`/api/brands/${bid}`).then((s) => {
      apply(s);
      const ref = pending.get(bid);
      if (ref) { pending.delete(bid); useReference(ref, !s.current); }
    }).catch((e) => setError(e.message));
  }, [bid]);

  // Supporting colours are worked out on the server (one implementation), debounced.
  const rtimer = useRef(null);
  useEffect(() => {
    if (!form) return;
    clearTimeout(rtimer.current);
    rtimer.current = setTimeout(() => post("/api/brands/resolve-colors", { colors: form.colors }).then(setResolved).catch((e) => setError(e.message)), 120);
  }, [form && JSON.stringify(form.colors)]);

  useEffect(() => {   // warn before leaving with unsaved changes
    const dirty = form && JSON.stringify(form) !== saved;
    const h = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
    addEventListener("beforeunload", h); return () => removeEventListener("beforeunload", h);
  }, [form, saved]);

  const run = async (label, fn) => {
    setError(""); setNotice(""); setBusy(label);
    try { return await fn(); } catch (e) { setError(e.message); return null; } finally { setBusy(null); }
  };

  if (!form) return html`<main class="wide"><a href="#/">← All brands</a><p class=${error ? "error" : ""}>${error || "Loading…"}</p></main>`;

  const b = st.brand;
  const dirty = JSON.stringify(form) !== saved;
  const setCore = (r, v) => { setForm((f) => ({ ...f, colors: { ...f.colors, [r]: v } })); setRoleSrc((s) => ({ ...s, [r]: "you" })); };
  const setDerived = (r, v) => setForm((f) => ({ ...f, colors: { ...f.colors, overrides: { ...f.colors.overrides, [r]: v } } }));
  const resetDerived = (r) => setForm((f) => { const o = { ...f.colors.overrides }; delete o[r]; return { ...f, colors: { ...f.colors, overrides: o } }; });
  const assign = (hex) => (meta.core_roles.includes(sel) ? setCore(sel, hex) : setDerived(sel, hex));
  const setFont = (r, v) => setForm((f) => ({ ...f, fonts: { ...f.fonts, [r]: v } }));

  const upload = (file) => run("upload", async () => {
    const fd = new FormData(); fd.append("file", file);
    useReference(await request("POST", `/api/brands/${bid}/reference`, fd), !st.current);
  });
  const recrop = (crop) => run("crop", async () => {
    const ex = await post(`/api/brands/${bid}/extract`, { reference_uri: form.reference_uri, crop });
    setForm((f) => ({ ...f, crop })); setExtraction(ex); applyRoles(ex);
  });
  const logo = (file) => run("logo", async () => {
    const fd = new FormData(); fd.append("file", file);
    const out = await request("POST", `/api/brands/${bid}/logo`, fd);
    setForm((f) => ({ ...f, logo_uri: out.uri, logo_url: out.url })); setRemoved(out.removed);
  });
  const suggest = () => run("suggest", async () => {
    const out = await post(`/api/brands/${bid}/suggest-fonts`, { reference_uri: form.reference_uri, crop: form.font_crop });
    setSuggestions(out.suggestions); setLastCost(costText(out, "round_cost")); setCost(costText(out, "total_cost"));
  });
  const save = () => run("save", async () => {
    const out = await post(`/api/brands/${bid}/save`, {
      name: form.name, colors: form.colors, fonts: form.fonts, logo_uri: form.logo_uri,
      reference_uri: form.reference_uri, crop: form.crop, font_crop: form.font_crop, note: form.note,
    });
    apply(out); setNotice("Saved. The brand is now available in the generate form and the builder preview.");
  });
  const restore = (rid) => run("restore", async () => { apply(await post(`/api/brands/${bid}/restore`, { revision_id: rid })); setNotice("Restored as a new version."); });
  // Status changes and renames refresh the header only; unsaved form edits are kept.
  const act = (path, body) => run(path, async () => {
    await post(`/api/brands/${bid}/${path}`, body);
    const s = await get(`/api/brands/${bid}`); setSt(s);
    if (path === "rename") { setForm((f) => ({ ...f, name: s.brand.name })); setSaved((j) => JSON.stringify({ ...JSON.parse(j), name: s.brand.name })); }
  });
  const rename = () => { const n = prompt("New name", b.name); if (n && n.trim()) act("rename", { name: n.trim() }); };

  const status = b.status === "retired" ? ["Retired", "gray"] : b.status === "draft" ? ["Unfinished", "amber"] : ["Active", "green"];

  return html`<main class="editor">
    <header class="edhead">
      <a href="#/">← All brands</a>
      <h1>${b.name} <span class=${`pill ${status[1]}`}>${status[0]}</span>${dirty && html` <span class="pill amber">Unsaved changes</span>`}</h1>
      <div class="edactions">
        <button class="secondary" onClick=${rename}>Rename</button>
        ${st.current && html`<a class="btnlink" href=${`/api/brands/${bid}/export`}>Export</a>`}
        ${b.status === "retired" ? html`<button class="secondary" onClick=${() => act("unretire")}>Restore brand</button>`
          : html`<button class="secondary" onClick=${() => act("retire")}>Retire</button>`}
      </div>
      <div class="cost" title="Calculated from your approved prices on the Models and prices screen">AI cost for this brand: <strong>${cost}</strong>${lastCost != null && html` · last suggestion ${lastCost}`}</div>
    </header>
    ${error && html`<p class="error" role="alert">${error}</p>`}
    ${notice && html`<p class="busy">${notice}</p>`}

    <div class="cols">
      <div class="left">
        <div class="panel"><h3>Reference image</h3>
          ${form.reference_url ? html`
            <div class="tools">${TOOLS.map(([k, l, t]) => html`<button type="button" class=${tool === k ? "tab on" : "tab"} title=${t} onClick=${() => setTool(k)}>${l}</button>`)}</div>
            <p class="hint toolhint">${TOOLS.find((x) => x[0] === tool)[2]}${tool === "pick" ? html` (now: <strong>${LABEL[sel]}</strong>)` : ""}.</p>
            <${ReferenceImage} url=${form.reference_url} tool=${tool} crop=${form.crop} fontCrop=${form.font_crop}
              onPick=${(hex) => { assign(hex); setPicked((p) => [hex, ...p.filter((x) => x !== hex)].slice(0, 6)); }}
              onCrop=${recrop} onFontCrop=${(box) => setForm((f) => ({ ...f, font_crop: box }))} />
            <div class="tools">
              ${form.crop && html`<button type="button" class="link" disabled=${!!busy} onClick=${() => recrop(null)}>Use the whole image for colours</button>`}
              ${form.font_crop && html`<button type="button" class="link" onClick=${() => setForm((f) => ({ ...f, font_crop: null }))}>Clear text area</button>`}
              <label class="filebtn secondary">Replace image<input type="file" hidden accept="image/jpeg,image/png,image/webp" onChange=${(e) => e.target.files[0] && upload(e.target.files[0])} /></label>
            </div>`
          : html`<div class="drop"><p>Upload one image from the client (a past ad or a website screenshot) to pull out its colours.</p>
              <input type="file" accept="image/jpeg,image/png,image/webp" disabled=${!!busy} onChange=${(e) => e.target.files[0] && upload(e.target.files[0])} /></div>`}
          ${busy === "upload" || busy === "crop" ? html`<p class="hint">Reading the colours…</p>` : ""}
          ${newSuggestion && extraction && html`<p class="busy">New colours were found in this image. Your current colours are kept until you
            <button class="link" onClick=${() => applyRoles(extraction)}>apply the suggestions</button>.</p>`}
          <${Swatches} swatches=${extraction?.swatches} picked=${picked} onUse=${assign} sel=${sel} />
        </div>

        <div class="panel">
          <${ColorRoles} meta=${meta} colors=${form.colors} resolved=${resolved} roleSrc=${roleSrc} sel=${sel} setSel=${setSel}
            setCore=${setCore} setDerived=${setDerived} resetDerived=${resetDerived} />
          <p class="hint">Click a role to select it, then click a colour above or on the image. “guess” means the colour wasn't found in the image.</p>
        </div>

        <${FontPanel} meta=${meta} fonts=${form.fonts} setFont=${setFont} sample=${form.name || "Brand"}
          canSuggest=${!!form.reference_uri} hasTextArea=${!!form.font_crop} busy=${busy} onSuggest=${suggest}
          suggestions=${suggestions} lastCost=${lastCost} />
        <${Logo} form=${form} resolved=${resolved} busy=${!!busy} onUpload=${logo} removed=${removed} />
        <${History} st=${st} busy=${!!busy} onRestore=${restore} />
      </div>

      <div class="right">
        <${Preview} meta=${meta} form=${form} />
        <div class="panel savebar">
          <label>Brand name<input type="text" value=${form.name} maxlength="80" onInput=${(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>Note (optional)<input type="text" value=${form.note} maxlength="200" placeholder="e.g. Darker primary from the new website" onInput=${(e) => setForm({ ...form, note: e.target.value })} /></label>
          <button disabled=${!!busy || !form.logo_uri || !form.name.trim()} onClick=${save}>${busy === "save" ? "Saving…" : st.current ? "Save changes" : "Save brand"}</button>
          <p class="hint">${!form.logo_uri ? "Upload the logo to save. " : ""}Saving creates a new version that is used straight away for new images. Older versions stay in the history.</p>
        </div>
      </div>
    </div>
  </main>`;
}
