import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, request, costText } from "./api.js";
import { Frame } from "../common/preview.js";
import { ChoicePicker } from "./choice.js";
import { BriefForm } from "./brief-form.js";
import { dropForm, formOfBrief, loadForm, roundBody, saveForm, summary, withRound } from "./brief.js";
import { fieldNames } from "./missing.js";
import { ColorPicker } from "./preview.js";

const POLL_MS = 700, MAX_DRAFTS = 3;

function DraftCard({ tid, meta, brief, d, palette, brand, canRetry, onRetry, onKeep }) {
  return html`<div class="panel draft" data-testid="draft-card" data-model=${d.model}>
    <h3>${d.model_label} <small>${d.effort || ""}</small> ${brief.kept_candidate_id === d.id && html`<span class="pill green">Kept</span>`}</h3>
    <p class="hint" data-testid="draft-cost">Cost ${costText(d)}${d.duration_ms != null ? ` · ${Math.round(d.duration_ms / 1000)} s` : ""}</p>
    ${d.status === "running" && html`<p class="busy">Designing… this can take a few minutes. You can leave this page.</p>`}
    ${d.status === "failed" && html`<p class="error">${d.error}</p>
      ${canRetry && html`<button class="secondary" onClick=${() => onRetry({ model: d.model, effort: d.effort })}>Try again</button>`}`}
    ${d.status === "ok" && d.has_design && html`
      <${Frame} width=${300} title=${`Draft by ${d.model_label}`} deps=${[d.id, palette, brand]}
        load=${() => request("POST", `/api/builder/templates/drafts/${tid}/candidates/${d.id}/preview`, { palette: brand ? null : palette, brand: brand || null })} />
      ${d.missing.length > 0 && html`<p class="warn" data-testid="draft-missing">Missing: ${fieldNames(meta, d.missing).join(", ")}</p>`}
      ${d.note && html`<p class="note">${d.note}</p>`}
      <button onClick=${() => onKeep(d)}>Keep this one</button>`}
  </div>`;
}

// One round: the drafts that had the same request (ADR 0013 #6). A retry or an added model stays in it.
function Round({ tid, meta, brief, round, palette, brand, onAdd, onKeep, onUse }) {
  const options = meta.ai_options.template_create;
  const [choice, setChoice] = useState(options.default);
  const drafts = brief.drafts.filter((d) => d.round === round.number);
  const open = !brief.saved_at && drafts.filter((d) => d.status === "ok" || d.status === "running").length < MAX_DRAFTS;
  return html`<section class="panel round" data-testid="round" data-round=${round.number}>
    <div class="row-head"><h2>Round ${round.number} ${round.changes.length > 0 && html`<small data-testid="round-changes">${round.changes.join(" · ")}</small>`}</h2>
      ${!brief.saved_at && html`<button class="link" data-testid="use-inputs" onClick=${() => onUse(round)}>Use these inputs</button>`}</div>
    <p class="hint">${summary(meta, round) || "Everything left to the AI"}</p>
    ${round.request_text && html`<details><summary>What the AI was asked</summary><pre class="airequest">${round.request_text}</pre></details>`}
    <div class="drafts">${drafts.map((d) => html`<${DraftCard} key=${d.id} tid=${tid} meta=${meta} brief=${brief} d=${d} palette=${palette} brand=${brand}
      canRetry=${open} onRetry=${(c) => onAdd(round, c)} onKeep=${onKeep} />`)}</div>
    ${open && html`<details><summary>Add a model to this round</summary>
      <p class="hint">It gets the same request as the drafts above, so you can compare them fairly. To change the request, use the form and ask for another round.</p>
      <${ChoicePicker} options=${options.models} value=${choice} onChange=${setChoice} label=${`Another draft in round ${round.number}`} testid="retry" withImage=${!!brief.reference_url} />
      <button class="secondary" onClick=${() => onAdd(round, choice)}>Make another draft</button></details>`}
  </section>`;
}

// The rounds of one brief beside its form (ADR 0013 #7). All drafts use the same sample content and colours.
export function Drafts({ tid, meta }) {
  const [brief, setBrief] = useState(null);
  const [form, setFormState] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [palette, setPalette] = useState("light");
  const [brand, setBrand] = useState("");
  const [tick, setTick] = useState(0);
  const setForm = (f) => { setFormState(f); saveForm(tid, f); };   // only what the owner changes is kept in the browser

  useEffect(() => {
    let timer, gone = false;
    const load = async () => {
      try {
        const b = await get(`/api/builder/templates/drafts/${tid}`);
        if (gone) return;
        setBrief(b);
        setFormState((f) => f || loadForm(meta, tid) || formOfBrief(meta, b));
        if (b.saved_at) dropForm(tid);
        if (b.drafts.some((d) => d.status === "running")) timer = setTimeout(load, POLL_MS);
      } catch (e) { if (!gone) setError(e.message); }
    };
    load();
    return () => { gone = true; clearTimeout(timer); };
  }, [tid, tick]);

  const act = async (fn) => {
    setError(""); setBusy(true);
    try { await fn(); setTick((n) => n + 1); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const url = `/api/builder/templates/drafts/${tid}`;
  const add = (round, choice) => act(() => post(`${url}/candidates`, { ...choice, round: round.number }));
  const nextRound = (e) => { e.preventDefault(); act(() => post(`${url}/rounds`, roundBody(form))); };
  const keep = async (d) => {
    setError("");
    try { await post(`${url}/candidates/${d.id}/keep`); location.hash = `#/t/${tid}`; }
    catch (e) { setError(e.message); }
  };
  const newBrief = async () => {
    setError("");
    if (loadForm(meta, "new") && !confirm("This replaces the unsent brief on the start page. Continue?")) return;
    try {
      const ref = brief.reference_id ? await get(`/api/references/${brief.reference_id}`) : null;
      saveForm("new", { ...form, method: ref ? "reference" : "prompt", ref: ref && { id: ref.id, name: ref.name, tags: ref.tags } });
      location.hash = "#/";
    } catch (e) { setError(e.message); }
  };

  if (!brief) return html`<main class="wide"><a href="#/">← All templates</a><p>${error || "Loading…"}</p></main>`;
  const saved = !!brief.saved_at;
  return html`<main class=${saved ? "wide" : "wide withform"}>
    <header class="edhead"><a href="#/">← All templates</a>
      <h1>${brief.name || "First drafts"}</h1>
      ${brief.has_template && html`<a href=${`#/t/${tid}`}>Back to the template</a>`}
      <div class="cost">AI cost so far: <strong>${costText(brief, "total_cost")}</strong></div></header>
    ${error && html`<p class="error" role="alert">${error}</p>`}
    ${saved && html`<p class="hint">The template has been saved, so its other drafts are gone. Make further changes in the template.</p>`}
    <div class=${saved ? "" : "formcols"}>
      ${!saved && html`<form class="panel sideform" data-testid="brief-form" onSubmit=${nextRound}>
        <h2>Change something and ask again</h2>
        ${brief.reference_url && html`<img class="refthumb" src=${brief.reference_url} alt="Reference ad" />`}
        <${BriefForm} meta=${meta} form=${form} setForm=${setForm} referenceId=${brief.reference_id} fromReference=${!!brief.reference_url} locked />
        <button disabled=${busy}>${busy ? "Starting…" : "Ask for another round"}</button>
        <p class="hint">Earlier drafts stay until the template is saved. To change the style${brief.reference_url ? " or reference" : ""}, start a new brief.</p>
        <button type="button" class="secondary" onClick=${newBrief}>Start a new brief</button>
      </form>`}
      <div>
        <${ColorPicker} meta=${meta} palette=${palette} brand=${brand} onPalette=${setPalette} onBrand=${setBrand} />
        ${[...brief.rounds].reverse().map((r) => html`<${Round} key=${r.number} tid=${tid} meta=${meta} brief=${brief} round=${r} palette=${palette} brand=${brand}
          onAdd=${add} onKeep=${keep} onUse=${(x) => setForm(withRound(meta, form, x))} />`)}
      </div>
    </div>
  </main>`;
}
