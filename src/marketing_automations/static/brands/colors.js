import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";

export const LABEL = {
  primary: "Primary", secondary: "Secondary", accent: "Accent", background: "Background", text: "Text",
  on_primary: "Text on primary", on_secondary: "Text on secondary", on_accent: "Text on accent",
  surface: "Surface", muted_text: "Muted text",
};
const HELP = {
  primary: "The main brand colour: banners, big shapes, buttons.",
  secondary: "A supporting colour, often softer.",
  accent: "Used sparingly to make things pop: badges, highlights.",
  background: "The page colour behind everything.",
  text: "Body text on the background.",
};
const SOURCE = { image: ["from image", ""], derived: ["worked out", "guess"], fallback: ["guess", "guess"], you: ["edited", "you"] };
const HEX = /^#[0-9A-Fa-f]{6}$/;

// Text box that only commits a complete #RRGGBB value, so half-typed colours never reach the preview.
function HexInput({ value, onChange }) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return html`<input type="text" value=${text} maxlength="7" spellcheck="false"
    onInput=${(e) => { const v = e.target.value.trim(); setText(v); if (HEX.test(v)) onChange(v.toUpperCase()); }}
    onBlur=${() => setText(value)} />`;
}

function Slot({ role, value, selected, onSelect, onChange, badge, extra }) {
  return html`<div class=${`role ${selected ? "sel" : ""}`} onClick=${() => onSelect(role)}>
    <button type="button" class="name" title=${HELP[role] || ""}>${LABEL[role]}</button>
    <input type="color" value=${value.toLowerCase()} onInput=${(e) => onChange(e.target.value.toUpperCase())} aria-label=${`${LABEL[role]} colour`} />
    <${HexInput} value=${value} onChange=${onChange} />
    <span>${badge}${extra}</span>
  </div>`;
}

export function Swatches({ swatches, picked, onUse, sel }) {
  const all = [...(swatches || []).map((s) => ({ ...s, label: `${Math.round(s.area * 100)}%` })), ...picked.map((h) => ({ hex: h, label: "picked" }))];
  if (!all.length) return null;
  return html`<div><p class="hint">Colours found${sel ? html` · click one to use it as <strong>${LABEL[sel]}</strong>` : ""}:</p>
    <div class="swatches">${all.map((s) => html`<button type="button" class="swatch" title=${`${s.hex} · ${s.label}`} onClick=${() => onUse(s.hex)}>
      <i style=${`background:${s.hex}`}></i><small>${s.hex.slice(1)}</small><small>${s.label}</small></button>`)}</div></div>`;
}

export function ColorRoles({ meta, colors, resolved, roleSrc, sel, setSel, setCore, setDerived, resetDerived }) {
  const auto = resolved?.auto || {};
  const all = resolved?.colors || {};
  return html`<div>
    <h3>Brand colours</h3>
    <div class="roles">${meta.core_roles.map((r) => {
      const src = roleSrc[r] && SOURCE[roleSrc[r]];
      return html`<${Slot} role=${r} value=${colors[r]} selected=${sel === r} onSelect=${setSel} onChange=${(v) => setCore(r, v)}
        badge=${src ? html`<span class=${`badge2 ${src[1]}`} title=${roleSrc[r] === "fallback" ? "Not found in the image; a sensible default" : ""}>${src[0]}</span>` : null} />`;
    })}</div>
    <details open><summary>Supporting colours <small class="hint">worked out automatically; override any of them</small></summary>
      <div class="roles">${meta.derived_roles.map((r) => html`<${Slot} role=${r} value=${all[r] || "#000000"} selected=${sel === r} onSelect=${setSel}
        onChange=${(v) => setDerived(r, v)}
        badge=${auto[r] === false ? html`<span class="badge2 you">override</span>` : html`<span class="badge2 auto">auto</span>`}
        extra=${auto[r] === false ? html` <button type="button" class="link" onClick=${(e) => { e.stopPropagation(); resetDerived(r); }}>Reset to auto</button>` : null} />`)}</div>
    </details>
  </div>`;
}
