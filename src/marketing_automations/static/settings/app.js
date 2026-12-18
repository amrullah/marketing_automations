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
    <${LayoutAids} />
    <p><a href="/">← Back to Generate</a></p>
  </main>`;
}
render(html`<${Settings} />`, document.getElementById("app"));
