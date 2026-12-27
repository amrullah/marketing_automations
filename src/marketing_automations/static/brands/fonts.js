import { html, useState } from "../vendor/htm-preact-standalone.module.js";

const CATS = [["serif", "Serif"], ["sans", "Sans-serif"], ["script", "Script"], ["display", "Display"]];
const ROLE = { heading: "Heading font", body: "Body text font" };
const face = (id) => `font-family:"cat-${id}", system-ui`;

function FontRole({ meta, role, value, onChange, sample }) {
  const [open, setOpen] = useState(false);
  const f = meta.fonts.find((x) => x.id === value);
  const choose = (id) => { onChange(id); setOpen(false); };
  return html`<div class="fontrole">
    <div class="row-head"><strong>${ROLE[role]}</strong>
      <button type="button" class="secondary" onClick=${() => setOpen(!open)}>${open ? "Close" : "Change"}</button></div>
    ${f ? html`<div class="current" style=${face(f.id)}>${sample}</div><small class="hint">${f.family} · ${f.category}</small>`
      : html`<p class="hint">Template default (each template uses its own ${role} font)</p>`}
    ${open && html`<div class="fontgrid">
      <button type="button" class=${`fontcard ${!value ? "on" : ""}`} onClick=${() => choose(null)}><b>Aa</b><small>Template default</small></button>
      ${CATS.map(([cat, label]) => meta.fonts.filter((x) => x.category === cat).map((x) => html`<button type="button"
        class=${`fontcard ${x.id === value ? "on" : ""}`} onClick=${() => choose(x.id)} title=${`${x.family} (${label})`}>
        <b style=${face(x.id)}>${sample}</b><small>${x.family} · ${label}</small></button>`))}
    </div>`}
  </div>`;
}

export function FontPanel({ meta, fonts, setFont, sample, canSuggest, hasTextArea, busy, onSuggest, suggestions, lastCost }) {
  return html`<div class="panel"><h3>Fonts <small>optional: without one, templates keep their own fonts</small></h3>
    ${meta.font_roles.map((r) => html`<${FontRole} meta=${meta} role=${r} value=${fonts[r]} sample=${sample}
      onChange=${(v) => setFont(r, v)} />`)}
    <div class="row-head"><span class="hint">${canSuggest
      ? (hasTextArea ? "The AI looks at the text area you marked on the image." : "Tip: mark the text area on the image first, so the AI looks at the lettering only.")
      : "Add a reference image to get font suggestions."}</span>
      <button type="button" class="secondary" disabled=${busy || !canSuggest || !meta.ai_configured} onClick=${onSuggest}
        title="Uses AI; costs about 1-2 cents">${busy === "suggest" ? "Looking at the lettering…" : "Suggest a font"}</button></div>
    ${!meta.ai_configured && html`<p class="hint">The AI isn't set up (no key for the chosen model's provider, see <a href="/models">Models and prices</a>), so suggestions are off. Picking fonts works.</p>`}
    ${suggestions && html`<div class="suggestions">
      <p class="hint">${suggestions.notes}${lastCost != null ? ` · cost ${lastCost}` : ""}</p>
      ${meta.font_roles.map((r) => html`<div><strong>${ROLE[r]}</strong>${(suggestions[r] || []).map((s) => html`<div class="sugg">
        <b style=${face(s.font_id)}>${sample}</b>
        <button type="button" class=${fonts[r] === s.font_id ? "secondary" : ""} disabled=${fonts[r] === s.font_id}
          onClick=${() => setFont(r, s.font_id)}>${fonts[r] === s.font_id ? "In use" : `Use ${s.family}`}</button>
        <p>${s.family}: ${s.why}</p></div>`)}</div>`)}
    </div>`}
  </div>`;
}
