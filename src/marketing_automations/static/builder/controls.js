import { html, useMemo } from "../vendor/htm-preact-standalone.module.js";
import { setFit } from "./layout.js";

const CATS = ["sans", "serif", "script", "display"];
const TEXT = new Set(["text", "rating"]);

function FontSelect({ meta, value, onChange, allowEmpty }) {
  return html`<select value=${value || ""} onChange=${(e) => onChange(e.target.value || null)}>
    ${allowEmpty && html`<option value="">(template default)</option>`}
    ${CATS.map((c) => html`<optgroup label=${c}>${meta.fonts.filter((f) => f.category === c).map((f) => html`<option value=${f.id}>${f.family}</option>`)}</optgroup>`)}
  </select>`;
}
const Range = ({ label, min, max, step = 1, value, onInput, onCommit, testid }) => html`<label class="range">${label} <output>${value}</output>
  <input type="range" data-testid=${testid} min=${min} max=${max} step=${step} value=${value} onInput=${(e) => onInput(+e.target.value)} onChange=${(e) => onCommit(+e.target.value)} /></label>`;

export function Controls({ meta, head, draft, onChange }) {
  const s = draft;
  const manifest = head.manifest;
  const doc = useMemo(() => new DOMParser().parseFromString(head.html, "text/html"), [head.html]);
  const optionals = useMemo(() => [...doc.querySelectorAll("[data-optional]")].map((el) => {
    const v = el.getAttribute("data-optional");
    return v || el.getAttribute("data-slot") || el.querySelector("[data-slot]")?.getAttribute("data-slot");
  }).filter(Boolean), [doc]);
  const tones = meta.guided_inputs.find((i) => i.id === "tone").options;
  const hasLogo = !!doc.querySelector('[data-slot="logo"]');
  const hasProduct = manifest.fields.some((f) => f.key === "product_image");
  const fieldKind = (k) => meta.fields.find((f) => f.key === k);
  const textKeys = manifest.fields.filter((f) => TEXT.has(fieldKind(f.key)?.kind) && fieldKind(f.key).kind === "text");

  const set = (path, value, opts = {}) => {   // immutable nested set on the settings draft
    const next = JSON.parse(JSON.stringify(s));
    let o = next; for (const p of path.slice(0, -1)) o = o[p] ??= {};
    o[path.at(-1)] = value;
    onChange(next, opts);
  };
  const slot = (k) => ({ font_role: "body", font_locked: false, locked_font_id: null, max_size: 48, min_size: 20, weight: 400, align: "left", letter_spacing: 0, line_height: 1.2, text_case: "none", fit: "shrink", ...(s.slots[k] || {}) });
  const setSlot = (k, field, v, opts) => set(["slots", k, field], v, opts) || null;
  const slotUpdate = (k, field, v, opts) => {
    const next = JSON.parse(JSON.stringify(s)); next.slots[k] = { ...slot(k), [field]: v }; onChange(next, opts);
  };
  const setBox = (k, field, raw) => {      // dragging writes the same values (ADR 0006 #1)
    const next = JSON.parse(JSON.stringify(s)); next.layout = next.layout || {};
    const b = { dx: 0, dy: 0, w: null, h: null, ...(next.layout[k] || {}) };
    b[field] = raw === "" ? null : Math.round(Number(raw));
    next.layout[k] = b; onChange(next, { now: true });
  };
  const resetBox = (k) => { const next = JSON.parse(JSON.stringify(s)); delete next.layout[k]; onChange(next, { now: true }); };
  const maxChars = (k, v) => onChange(s, { now: true, extra: { max_chars: { [k]: v } } });

  return html`<div class="panel controls"><h3>Controls <small>instant, no AI</small></h3>
    <details open><summary>Tone</summary>
      <label>Background <select data-testid="ctl-tone" value=${s.tone || "follow"} onChange=${(e) => set(["tone"], e.target.value, { now: true })}>
        ${tones.map((o) => html`<option value=${o.id} selected=${o.id === (s.tone || "follow")}>${o.label}</option>`)}</select></label>
      <p class="hint">A fixed tone swaps the brand's background and text colours when needed. Check the brand's logo and colours in the preview: they stay the same.</p></details>
    <details open><summary>Fonts</summary>
      <label>Heading font <${FontSelect} meta=${meta} value=${s.default_fonts.heading} onChange=${(v) => set(["default_fonts", "heading"], v, { now: true })} /></label>
      <label>Body font <${FontSelect} meta=${meta} value=${s.default_fonts.body} onChange=${(v) => set(["default_fonts", "body"], v, { now: true })} /></label>
      <p class="hint">A brand's own fonts replace these, except where a text style is locked below.</p></details>
    <details open><summary>Text</summary>
      ${textKeys.map((f) => { const k = f.key, x = slot(k); return html`<fieldset><legend>${fieldKind(k).label}</legend>
        <label>Text size <select data-testid=${`ctl-${k}-fit`} value=${x.fit} onChange=${(e) => onChange(setFit(s, k, e.target.value), { now: true })}>
          <option value="shrink">Shrink to fit</option><option value="fixed">Fixed size</option></select></label>
        ${x.fit === "fixed"
          ? html`<${Range} label="Font size" min=${6} max=${200} value=${x.max_size} testid=${`ctl-${k}-font-size`}
              onInput=${(v) => onChange(setFit(s, k, "fixed", v))} onCommit=${(v) => onChange(setFit(s, k, "fixed", v), { now: true })} />`
          : html`<${Range} label="Max size" min=${12} max=${200} value=${x.max_size} onInput=${(v) => slotUpdate(k, "max_size", v)} onCommit=${(v) => slotUpdate(k, "max_size", v, { now: true })} />
        <${Range} label="Min size" min=${8} max=${x.max_size} value=${Math.min(x.min_size, x.max_size)} onInput=${(v) => slotUpdate(k, "min_size", v)} onCommit=${(v) => slotUpdate(k, "min_size", v, { now: true })} />`}
        <div class="grid2">${[["dx", "Across (px)"], ["dy", "Down (px)"], ["w", "Box width (px)"], ["h", "Box height (px)"]].map(([f, label]) => html`<label>${label}
          <input type="number" data-testid=${`ctl-${k}-${f}`} placeholder=${f === "w" || f === "h" ? "auto" : "0"} value=${s.layout?.[k]?.[f] ?? (f === "w" || f === "h" ? "" : 0)}
            onChange=${(e) => setBox(k, f, e.target.value)} /></label>`)}</div>
        ${s.layout?.[k] && html`<button class="link" data-testid=${`ctl-${k}-reset`} onClick=${() => resetBox(k)}>Reset position and box</button>`}
        <div class="grid2">
          <label>Uses <select value=${x.font_role} onChange=${(e) => slotUpdate(k, "font_role", e.target.value, { now: true })}><option value="heading">Heading font</option><option value="body">Body font</option></select></label>
          <label>Weight <select value=${x.weight} onChange=${(e) => slotUpdate(k, "weight", +e.target.value, { now: true })}><option value="400">Regular</option><option value="700">Bold</option></select></label>
          <label>Align <select value=${x.align} onChange=${(e) => slotUpdate(k, "align", e.target.value, { now: true })}><option value="left">Left</option><option value="center">Center</option><option value="right">Right</option></select></label>
          <label>Case <select value=${x.text_case} onChange=${(e) => slotUpdate(k, "text_case", e.target.value, { now: true })}><option value="none">As typed</option><option value="upper">UPPER</option><option value="lower">lower</option><option value="capitalize">Capitalise</option></select></label>
        </div>
        <${Range} label="Line spacing" min=${0.8} max=${2} step=${0.05} value=${x.line_height} onInput=${(v) => slotUpdate(k, "line_height", v)} onCommit=${(v) => slotUpdate(k, "line_height", v, { now: true })} />
        <${Range} label="Letter spacing (em)" min=${-0.05} max=${0.3} step=${0.005} value=${x.letter_spacing} onInput=${(v) => slotUpdate(k, "letter_spacing", v)} onCommit=${(v) => slotUpdate(k, "letter_spacing", v, { now: true })} />
        <label>Max characters <input type="number" min="1" max=${fieldKind(k).max_chars} value=${f.max_chars} onChange=${(e) => maxChars(k, +e.target.value)} /> <small>(limit ${fieldKind(k).max_chars})</small></label>
        <label class="inline"><input type="checkbox" checked=${x.font_locked} onChange=${(e) => slotUpdate(k, "font_locked", e.target.checked, { now: true })} /> Lock font (brands can't replace it)</label>
        ${x.font_locked && html`<label>Locked font <${FontSelect} meta=${meta} value=${x.locked_font_id || s.default_fonts[x.font_role]} onChange=${(v) => slotUpdate(k, "locked_font_id", v, { now: true })} /></label>`}
      </fieldset>`; })}</details>
    ${hasProduct && html`<details><summary>Product image</summary>
      <label>Position <select value=${s.product_image.position} onChange=${(e) => set(["product_image", "position"], e.target.value, { now: true })}>${meta.positions.map((p) => html`<option value=${p}>${p.replace("_", " ")}</option>`)}</select></label>
      <${Range} label="Size" min=${0.3} max=${2} step=${0.05} value=${s.product_image.scale} onInput=${(v) => set(["product_image", "scale"], v)} onCommit=${(v) => set(["product_image", "scale"], v, { now: true })} />
      <div class="grid2"><label>Nudge across (px) <input type="number" value=${s.product_image.offset_x} onChange=${(e) => set(["product_image", "offset_x"], +e.target.value, { now: true })} /></label>
        <label>Nudge down (px) <input type="number" value=${s.product_image.offset_y} onChange=${(e) => set(["product_image", "offset_y"], +e.target.value, { now: true })} /></label></div>
      <fieldset class="inline"><legend>Expected image</legend>
        ${["cutout", "photo"].map((m) => html`<label class="inline"><input type="radio" name="pmode" checked=${manifest.product_image_mode === m} onChange=${() => onChange(s, { now: true, extra: { product_image_mode: m } })} /> ${m === "cutout" ? "Cut-out (transparent)" : "Photo (with background)"}</label>`)}</fieldset></details>`}
    ${hasLogo && html`<details><summary>Logo</summary>
      <label>Corner <select value=${s.logo.corner} onChange=${(e) => set(["logo", "corner"], e.target.value, { now: true })}>${meta.logo_corners.map((c) => html`<option value=${c}>${c.replace("_", " ")}</option>`)}</select></label>
      <${Range} label="Height (px)" min=${16} max=${200} value=${s.logo.height} onInput=${(v) => set(["logo", "height"], v)} onCommit=${(v) => set(["logo", "height"], v, { now: true })} /></details>`}
    ${optionals.length > 0 && html`<details><summary>Optional elements</summary>${optionals.map((name) => html`<label class="inline">
      <input type="checkbox" checked=${!(s.hidden || []).includes(name)} onChange=${(e) => set(["hidden"], e.target.checked ? s.hidden.filter((h) => h !== name) : [...(s.hidden || []), name], { now: true })} />
      Show “${name}” <small>(hidden elements aren't asked for in the generate form)</small></label>`)}</details>`}
  </div>`;
}
