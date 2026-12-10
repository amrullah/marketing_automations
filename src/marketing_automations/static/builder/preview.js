import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { post, request } from "./api.js";

// One sandboxed iframe (no same-origin access). The server compiles the document; the browser only displays it.
function Frame({ tid, palette, brand, mode, values, productUri, settings, width }) {
  const [doc, setDoc] = useState("");
  const [err, setErr] = useState("");
  const timer = useRef(null);
  useEffect(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {   // debounced ~150 ms
      try { setDoc(await request("POST", `/api/builder/templates/${tid}/preview`, { palette: brand ? null : palette, brand: brand || null, mode, values, product_uri: productUri, settings })); setErr(""); }
      catch (e) { setErr(e.message); }
    }, 150);
    return () => clearTimeout(timer.current);
  }, [tid, palette, brand, mode, JSON.stringify(values), productUri, JSON.stringify(settings)]);
  const k = width / 1080;
  return html`<div class="frame" style=${`width:${width}px;height:${1350 * k}px`}>
    ${err ? html`<p class="error">${err}</p>`
      : html`<iframe sandbox="allow-scripts" srcdoc=${doc} title=${`Preview ${palette || brand}`} style=${`width:1080px;height:1350px;transform:scale(${k});transform-origin:0 0`}></iframe>`}</div>`;
}

export function Preview({ tid, meta, head, draft }) {
  const [palette, setPalette] = useState("light");
  const [brand, setBrand] = useState("");
  const [mode, setMode] = useState("long");
  const [grid, setGrid] = useState(false);
  const [values, setValues] = useState({});
  const [productUri, setProductUri] = useState(null);
  const textFields = head.manifest.fields.filter((f) => ["text"].includes(meta.fields.find((m) => m.key === f.key)?.kind) && !(draft.hidden || []).includes(f.key));
  const label = (k) => meta.fields.find((m) => m.key === k)?.label || k;

  const upload = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { const r = await request("POST", `/api/builder/templates/${tid}/sample-image`, fd); setProductUri(r.uri); } catch (err) { alert(err.message); }
  };
  const common = { tid, brand, mode, values, productUri, settings: draft };
  return html`<div class="panel preview"><div class="row-head"><h3>Preview</h3>
      <label class="inline">Text length
        <select value=${mode} onChange=${(e) => setMode(e.target.value)}><option value="short">Short</option><option value="long">Long</option><option value="max">Maximum</option></select></label>
      <label class="inline"><input type="checkbox" checked=${grid} onChange=${(e) => setGrid(e.target.checked)} disabled=${!!brand} /> All palettes</label></div>
    <div class="palettes">
      <label class="inline">Colours
        <select value=${brand} onChange=${(e) => setBrand(e.target.value)}><option value="">Preset palettes</option>
          ${meta.brands.map((b) => html`<option value=${b.id}>Brand: ${b.name}</option>`)}</select></label>
      ${!brand && meta.palettes.map((p) => html`<button class=${p === palette ? "tab on" : "tab"} onClick=${() => { setPalette(p); setGrid(false); }}>${p}</button>`)}
    </div>
    <div class=${grid && !brand ? "pgrid" : ""}>
      ${grid && !brand ? meta.palettes.map((p) => html`<figure><${Frame} ...${common} palette=${p} width=${190} /><figcaption>${p}</figcaption></figure>`)
        : html`<${Frame} ...${common} palette=${palette} width=${400} />`}
    </div>
    <details><summary>Try your own text or product image</summary>
      ${textFields.map((f) => html`<label>${label(f.key)}<input type="text" maxlength=${f.max_chars} value=${values[f.key] || ""}
        onInput=${(e) => setValues({ ...values, [f.key]: e.target.value })} placeholder="(sample text)" /></label>`)}
      <label>Product image (${head.manifest.product_image_mode === "cutout" ? "cut-out" : "photo"} expected)<input type="file" accept="image/jpeg,image/png,image/webp" onChange=${upload} /></label>
      ${productUri && html`<button class="link" onClick=${() => setProductUri(null)}>Use the built-in sample</button>`}</details>
  </div>`;
}
