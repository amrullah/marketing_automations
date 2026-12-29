import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { post, request } from "./api.js";

import { Frame as SharedFrame } from "../common/preview.js";
import { cleanUp, takeFiles, PHOTO_BACKGROUNDS } from "../common/cleanup.js";
import { Overlay } from "./overlay.js";
import { warnings } from "./layout.js";

// The builder's preview: the shared sandboxed frame, loading the builder's own preview document.
function Frame({ tid, palette, brand, mode, values, productUri, settings, width, nextToken, testid, overlay }) {
  const load = () => request("POST", `/api/builder/templates/${tid}/preview`, { palette: brand ? null : palette, brand: brand || null, mode, values, product_uri: productUri, settings, token: nextToken ? nextToken() : "" });
  return html`<${SharedFrame} load=${load} width=${width} title=${`Preview ${palette || brand}`} testid=${testid} overlay=${overlay}
    deps=${[tid, palette, brand, mode, JSON.stringify(values), productUri, JSON.stringify(settings)]} />`;
}

// Preset palettes or one brand's colours, logo and fonts. Shared by the editor preview and the first drafts.
export function ColorPicker({ meta, palette, brand, onPalette, onBrand }) {
  return html`<div class="palettes">
    <label class="inline">Colours
      <select value=${brand} onChange=${(e) => onBrand(e.target.value)}><option value="">Preset palettes</option>
        ${meta.brands.map((b) => html`<option value=${b.id}>Brand: ${b.name}</option>`)}</select></label>
    ${!brand && meta.palettes.map((p) => html`<button class=${p === palette ? "tab on" : "tab"} onClick=${() => onPalette(p)}>${p}</button>`)}
  </div>`;
}

export function Preview({ tid, meta, head, draft, aids, onLive, onCommit, onNudge }) {
  const [palette, setPalette] = useState("light");
  const [brand, setBrand] = useState("");
  const [mode, setMode] = useState("long");
  const [grid, setGrid] = useState(false);
  const [values, setValues] = useState({});
  const [productUri, setProductUri] = useState(null);
  const textFields = head.manifest.fields.filter((f) => ["text"].includes(meta.fields.find((m) => m.key === f.key)?.kind) && !(draft.hidden || []).includes(f.key));
  const label = (k) => meta.fields.find((m) => m.key === k)?.label || k;

  const upload = async (e) => {
    const [picked] = takeFiles(e);
    const f = picked && await cleanUp(picked, { removeBackground: true, backgrounds: PHOTO_BACKGROUNDS });
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { const r = await request("POST", `/api/builder/templates/${tid}/sample-image`, fd); setProductUri(r.uri); } catch (err) { alert(err.message); }
  };
  const common = { tid, brand, mode, values, productUri, settings: draft };

  // The preview document reports each element's rectangle; only the latest load's report is used.
  const seq = useRef(0), latest = useRef("");
  const [rects, setRects] = useState({});
  const nextToken = () => (latest.current = String(++seq.current));
  useEffect(() => {
    const on = (e) => { if (e.data?.type === "layout-rects" && e.data.token === latest.current) setRects(e.data.rects); };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, []);
  const warn = warnings(rects, aids.safe_margin_px);
  return html`<div class="panel preview"><div class="row-head"><h3>Preview</h3>
      <label class="inline">Text length
        <select value=${mode} onChange=${(e) => setMode(e.target.value)}><option value="short">Short</option><option value="long">Long</option><option value="max">Maximum</option></select></label>
      <label class="inline"><input type="checkbox" checked=${grid} onChange=${(e) => setGrid(e.target.checked)} disabled=${!!brand} /> All palettes</label></div>
    <${ColorPicker} meta=${meta} palette=${palette} brand=${brand} onBrand=${setBrand}
      onPalette=${(p) => { setPalette(p); setGrid(false); }} />
    <div class=${grid && !brand ? "pgrid" : ""}>
      ${grid && !brand ? meta.palettes.map((p) => html`<figure><${Frame} ...${common} palette=${p} width=${190} /><figcaption>${p}</figcaption></figure>`)
        : html`<${Frame} ...${common} palette=${palette} width=${400} nextToken=${nextToken} testid="preview-frame"
            overlay=${html`<${Overlay} rects=${rects} settings=${draft} aids=${aids} onLive=${onLive} onCommit=${onCommit} onNudge=${onNudge} />`} />`}
    </div>
    ${Object.keys(warn).length > 0 && html`<ul class="layout-warnings" data-testid="layout-warnings">${Object.entries(warn).map(([n, m]) => html`<li>${n}: ${m.join(", ")} (does not block saving)</li>`)}</ul>`}
    <details><summary>Try your own text or product image</summary>
      ${textFields.map((f) => html`<label>${label(f.key)}<input type="text" maxlength=${f.max_chars} value=${values[f.key] || ""}
        onInput=${(e) => setValues({ ...values, [f.key]: e.target.value })} placeholder="(sample text)" /></label>`)}
      <label>Product image (${head.manifest.product_image_mode === "cutout" ? "cut-out" : "photo"} expected)<input type="file" data-testid="sample-image-input" accept="image/jpeg,image/png,image/webp" onChange=${upload} /></label>
      ${productUri && html`<button class="link" onClick=${() => setProductUri(null)}>Use the built-in sample</button>`}</details>
  </div>`;
}
