// What a first draft left out, and the guided way to add it through the chat.
import { html } from "../vendor/htm-preact-standalone.module.js";

export const fieldNames = (meta, keys) => keys.map((k) => (meta.fields.find((f) => f.key === k)?.label || k).toLowerCase());

export function MissingNote({ meta, note, busy, onUse, onDismiss }) {
  const many = note.fields.length > 1;
  return html`<div class="panel missing-note" data-testid="missing-note">
    <p class="warn">This design has no ${fieldNames(meta, note.fields).join(" or ")}. Ask the AI to add ${many ? "them" : "it"}:</p>
    <p>“${note.message}”</p>
    <button disabled=${busy} onClick=${() => onUse(note.message)}>Use this message</button>
    <button class="link" disabled=${busy} onClick=${onDismiss}>Dismiss</button></div>`;
}
