import { html } from "../vendor/htm-preact-standalone.module.js";

export function TagFilter({ tags, active, onToggle }) {
  if (!tags.length) return null;
  return html`<div class="chips" data-testid="ref-tag-filter">
    ${tags.map((t) => html`<button type="button" class=${active.includes(t.text) ? "chip on" : "chip"}
      onClick=${() => onToggle(t.text)}>${t.text} · ${t.count}</button>`)}</div>`;
}

export function Grid({ items, selectedId, onSelect }) {
  return html`<div class="refgrid">
    ${items.map((r) => html`<button type="button" data-testid="ref-card" key=${r.id} title=${r.tags.length ? `${r.name} — ${r.tags.join(", ")}` : r.name}
      class=${`refcard${r.id === selectedId ? " on" : ""}${r.status === "retired" ? " retired" : ""}`} onClick=${() => onSelect(r)}>
      <img src=${r.thumb_url} alt=${r.name} loading="lazy" />
      <b>${r.name}</b>
      <small>${r.status === "retired" ? "Retired · " : ""}${r.tags.join(", ")}${r.tags.length ? " · " : ""}${r.template_count} template${r.template_count === 1 ? "" : "s"}</small>
    </button>`)}</div>`;
}
