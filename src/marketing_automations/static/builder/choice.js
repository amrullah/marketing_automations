import { html } from "../vendor/htm-preact-standalone.module.js";

// The model and effort of one AI action (ADR 0012). `options` are the models the builder offers for it.
const priceText = (p) => p ? ` · ${p.up_to ? "up to " : ""}$${p.input} in / $${p.output} out per million tokens` : "";

export function effortFor(option, wanted) {
  const can = option?.effort_levels || [];
  return can.includes(wanted) ? wanted : can.includes("medium") ? "medium" : can[0] ?? null;
}

export function ChoicePicker({ options, value, onChange, label, testid, withImage, disabled }) {
  const reason = (o) => (withImage ? o.blocked_with_image : o.blocked);
  const chosen = options.find((o) => o.model === value.model);
  const can = chosen?.effort_levels || [];
  return html`<div class="choice">
    <select aria-label=${`${label}: model`} data-testid=${`${testid}-model`} value=${value.model} disabled=${disabled}
      onChange=${(e) => onChange({ model: e.target.value, effort: effortFor(options.find((o) => o.model === e.target.value), value.effort) })}>
      ${!chosen && html`<option value=${value.model}>${value.model} (not available)</option>`}
      ${options.map((o) => html`<option value=${o.model} disabled=${!!reason(o)} selected=${o.model === value.model}>${o.label} · ${o.provider}${priceText(o.price)}${reason(o) ? " (cannot be chosen)" : ""}</option>`)}
    </select>
    ${can.length ? html`<select class="effort" aria-label=${`${label}: effort`} data-testid=${`${testid}-effort`} value=${value.effort} disabled=${disabled}
        onChange=${(e) => onChange({ ...value, effort: e.target.value })}>
        ${can.map((l) => html`<option value=${l} selected=${l === value.effort}>${l}</option>`)}</select>`
      : html`<span class="hint">No effort levels</span>`}
  </div>
  ${chosen && reason(chosen) && html`<p class="error">${chosen.label}: ${reason(chosen)}</p>`}`;
}

export function BlockedModels({ options, withImage }) {
  const blocked = options.filter((o) => (withImage ? o.blocked_with_image : o.blocked));
  if (!blocked.length) return null;
  return html`<details data-testid="blocked-models" open><summary>Models that cannot be chosen</summary>
    <ul class="hint">${blocked.map((o) => html`<li>${o.label}: ${withImage ? o.blocked_with_image : o.blocked}</li>`)}</ul></details>`;
}
