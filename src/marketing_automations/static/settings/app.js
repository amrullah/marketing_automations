import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, put } from "../builder/api.js";

const ROWS = [
  ["hook_max_words", "Hook (headline): most words"],
  ["cta_max_words", "Call to action: most words"],
  ["total_max_words", "All text on the image: most words"],
];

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
    <p><a href="/">← Back to Generate</a></p>
  </main>`;
}
render(html`<${Settings} />`, document.getElementById("app"));
