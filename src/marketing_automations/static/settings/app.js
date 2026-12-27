import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, put } from "../builder/api.js";

const ROWS = [
  ["hook_max_words", "Hook (headline): most words"],
  ["cta_max_words", "Call to action: most words"],
  ["total_max_words", "All text on the image: most words"],
];

const AIDS = [
  ["snap_px", "Snap distance (px)"],
  ["nudge_px", "Arrow-key step (px)"],
  ["nudge_shift_px", "Shift + arrow-key step (px)"],
  ["min_box_px", "Smallest box when resizing (px)"],
  ["safe_margin_px", "Safe margin from the canvas edge (px)"],
];

function LayoutAids() {
  const [aids, setAids] = useState(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/settings/layout-aids").then(setAids).catch((e) => setError(e.message)); }, []);
  const save = async () => {
    setSaved(false); setError("");
    try { setAids(await put("/api/settings/layout-aids", Object.fromEntries(AIDS.map(([k]) => [k, Number(aids[k])])))); setSaved(true); }
    catch (e) { setError(e.message); }
  };
  if (!aids) return html`<p>${error || "Loading…"}</p>`;
  return html`<section class="panel"><h3>Template Builder: dragging aids</h3>
    <p class="hint">Sizes are in canvas pixels (the canvas is 1080 × 1350). They apply to every template, the next time the builder opens.</p>
    ${AIDS.map(([k, label]) => html`<label>${label}<input type="number" min="0" data-testid=${`aid-${k}`} value=${aids[k]}
      onInput=${(e) => { setSaved(false); setAids({ ...aids, [k]: e.target.value }); }} /></label>`)}
    <p><button data-testid="save-aids" onClick=${save}>Save</button>
      ${saved && html` <span class="ok" data-testid="aids-saved">Saved.</span>`}</p>
    ${error && html`<p class="error" role="alert">${error}</p>`}</section>`;
}

function AIFeatures() {
  const [data, setData] = useState(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/settings/ai-features").then(setData).catch((e) => setError(e.message)); }, []);
  if (!data) return html`<p>${error || "Loading…"}</p>`;
  const { features, options, labels } = data;
  const choose = (f, choice) => { setSaved(false); setData({ ...data, features: { ...features, [f]: choice } }); };
  const levels = (f, model) => options[f].find((o) => o.model === model)?.effort_levels || [];
  const pickModel = (f, model) => {
    const can = levels(f, model), now = features[f].effort;
    choose(f, { model, effort: can.includes(now) ? now : can.includes("medium") ? "medium" : can[0] ?? null });
  };
  const save = async () => {
    setSaved(false); setError("");
    try { setData(await put("/api/settings/ai-features", features)); setSaved(true); } catch (e) { setError(e.message); }
  };
  // One line per blocked model and reason, naming the features only when it is not blocked for all of them.
  const reasons = {};
  Object.entries(options).forEach(([f, list]) => list.filter((o) => o.blocked).forEach((o) => {
    (reasons[`${o.label}: ${o.blocked}`] ||= []).push(labels[f]); }));
  const all = Object.keys(options).length;
  return html`<section class="panel"><h3>AI features</h3>
    <p class="hint">The model and effort level each feature uses. More effort can give better results, but costs more. Changes apply to the next AI call.</p>
    <table><tr><th>Feature</th><th>Model</th><th>Effort</th></tr>
      ${Object.entries(labels).map(([f, label]) => { const { model, effort } = features[f]; const can = levels(f, model); return html`<tr>
        <td>${label}</td>
        <td><select aria-label=${`${label}: model`} data-testid=${`feature-model-${f}`} value=${model} onChange=${(e) => pickModel(f, e.target.value)}>
          ${!options[f].some((o) => o.model === model) && html`<option value=${model}>${model} (not available)</option>`}
          ${options[f].map((o) => html`<option value=${o.model} disabled=${!!o.blocked} selected=${o.model === model}>${o.label}${o.blocked ? " (cannot be chosen)" : ""}</option>`)}</select></td>
        <td>${can.length ? html`<select aria-label=${`${label}: effort`} data-testid=${`feature-effort-${f}`} value=${effort} onChange=${(e) => choose(f, { model, effort: e.target.value })}>
          ${!can.includes(effort) && html`<option value=${effort}>${effort} (not supported)</option>`}
          ${can.map((l) => html`<option value=${l} selected=${l === effort}>${l}</option>`)}</select>` : html`<span class="hint">No levels</span>`}</td></tr>`; })}
    </table>
    ${Object.keys(reasons).length > 0 && html`<ul class="hint" data-testid="blocked-models">${Object.entries(reasons).map(([text, fs]) =>
      html`<li>${text}${fs.length < all ? ` (${fs.join(", ")})` : ""}</li>`)}</ul>`}
    <p><button data-testid="save-features" onClick=${save}>Save</button>
      ${saved && html` <span class="ok" data-testid="features-saved">Saved.</span>`}
      <span class="hint"> <a href="/models" data-testid="models-link">Models and prices</a></span></p>
    ${error && html`<p class="error" role="alert">${error}</p>`}</section>`;
}

function Settings() {
  const [limits, setLimits] = useState(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/settings/instant-checks").then(setLimits).catch((e) => setError(e.message)); }, []);
  const save = async () => {
    setSaved(false); setError("");
    try { setLimits(await put("/api/settings/instant-checks", Object.fromEntries(ROWS.map(([k]) => [k, Number(limits[k])])))); setSaved(true); }
    catch (e) { setError(e.message); }
  };
  if (!limits) return html`<main><p>${error || "Loading…"}</p></main>`;
  return html`<main>
    <h1>Settings</h1>
    <section class="panel"><h3>Instant checks</h3>
      <p class="hint">The Generate page warns when copy goes over these limits, counted in words. Warnings never stop you generating. They apply to every brand and template.</p>
      ${ROWS.map(([k, label]) => html`<label>${label}<input type="number" min="1" max="200" data-testid=${`limit-${k}`} value=${limits[k]}
        onInput=${(e) => { setSaved(false); setLimits({ ...limits, [k]: e.target.value }); }} /></label>`)}
      <p><button data-testid="save-limits" onClick=${save}>Save</button>
        ${saved && html` <span class="ok" data-testid="limits-saved">Saved. The Generate page uses these the next time it loads.</span>`}</p>
      ${error && html`<p class="error" role="alert">${error}</p>`}
    </section>
    <${AIFeatures} />
    <${LayoutAids} />
    <p><a href="/">← Back to Generate</a></p>
  </main>`;
}
render(html`<${Settings} />`, document.getElementById("app"));
