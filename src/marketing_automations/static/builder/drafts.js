import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request, costText } from "./api.js";
import { Frame } from "../common/preview.js";
import { ChoicePicker } from "./choice.js";
import { fieldNames } from "./missing.js";

const POLL_MS = 700;

// The drafts of one brief, side by side (ADR 0012 #2). All use the same sample content and palette.
export function Drafts({ tid, meta, fresh }) {
  const [brief, setBrief] = useState(null);
  const [error, setError] = useState("");
  const [palette, setPalette] = useState("light");
  const options = meta.ai_options.template_create;
  const [choice, setChoice] = useState(options.default);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let timer, gone = false;
    const load = async () => {
      try {
        const b = await get(`/api/builder/templates/drafts/${tid}`);
        if (gone) return;
        setBrief(b);
        // A single first draft is kept by itself, and the template opens.
        if (fresh && b.drafts.length === 1 && b.kept_candidate_id) return location.replace(`#/t/${tid}`);
        if (b.drafts.some((d) => d.status === "running")) timer = setTimeout(load, POLL_MS);
      } catch (e) { if (!gone) setError(e.message); }
    };
    load();
    return () => { gone = true; clearTimeout(timer); };
  }, [tid, tick]);

  const act = async (fn) => { setError(""); try { await fn(); setTick((n) => n + 1); } catch (e) { setError(e.message); } };
  const keep = async (d) => {
    setError("");
    try { await post(`/api/builder/templates/drafts/${tid}/candidates/${d.id}/keep`); location.hash = `#/t/${tid}`; }
    catch (e) { setError(e.message); }
  };
  const add = () => act(() => post(`/api/builder/templates/drafts/${tid}/candidates`, choice));

  if (!brief) return html`<main class="wide"><a href="#/">← All templates</a><p>${error || "Loading…"}</p></main>`;
  const saved = !!brief.saved_at;
  const room = brief.drafts.filter((d) => d.status !== "failed").length < 3;
  return html`<main class="wide">
    <header class="edhead"><a href="#/">← All templates</a>
      <h1>${brief.name || "First drafts"}</h1>
      ${brief.has_template && html`<a href=${`#/t/${tid}`}>Back to the template</a>`}
      <div class="cost">AI cost so far: <strong>${costText(brief, "total_cost")}</strong></div></header>
    <p class="hint">${brief.prompt || "From a reference ad"}</p>
    ${brief.reference_url && html`<img class="refthumb" src=${brief.reference_url} alt="Reference ad" />`}
    ${error && html`<p class="error" role="alert">${error}</p>`}
    ${saved && html`<p class="hint">The template has been saved, so its other drafts are gone.</p>`}
    <div class="palettes">${meta.palettes.map((p) => html`<button class=${p === palette ? "tab on" : "tab"} onClick=${() => setPalette(p)}>${p}</button>`)}</div>
    <div class="drafts">${brief.drafts.map((d) => html`<div class="panel draft" data-testid="draft-card" data-model=${d.model} key=${d.id}>
      <h3>${d.model_label} <small>${d.effort || ""}</small> ${brief.kept_candidate_id === d.id && html`<span class="pill green">Kept</span>`}</h3>
      <p class="hint" data-testid="draft-cost">Cost ${costText(d)}${d.duration_ms != null ? ` · ${Math.round(d.duration_ms / 1000)} s` : ""}</p>
      ${d.status === "running" && html`<p class="busy">Designing… this can take a few minutes. You can leave this page.</p>`}
      ${d.status === "failed" && html`<p class="error">${d.error}</p>
        ${!saved && room && html`<button class="secondary" onClick=${() => act(() => post(`/api/builder/templates/drafts/${tid}/candidates`, { model: d.model, effort: d.effort }))}>Try again</button>`}`}
      ${d.status === "ok" && d.has_design && html`
        <${Frame} width=${300} title=${`Draft by ${d.model_label}`} deps=${[d.id, palette]}
          load=${() => request("POST", `/api/builder/templates/drafts/${tid}/candidates/${d.id}/preview`, { palette })} />
        ${d.missing.length > 0 && html`<p class="warn" data-testid="draft-missing">Missing: ${fieldNames(meta, d.missing).join(", ")}</p>`}
        ${d.note && html`<p class="note">${d.note}</p>`}
        <button onClick=${() => keep(d)}>Keep this one</button>`}
    </div>`)}</div>
    ${!saved && room && html`<div class="panel"><h3>Try another model on this brief</h3>
      <${ChoicePicker} options=${options.models} value=${choice} onChange=${setChoice} label="Another draft" testid="retry" withImage=${!!brief.reference_url} />
      <button class="secondary" onClick=${add}>Make another draft</button></div>`}
  </main>`;
}
