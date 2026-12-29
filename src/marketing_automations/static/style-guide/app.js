// The Style guide: every option of the guided inputs that has a drawing, side by side. Read-only.
import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get } from "../builder/api.js";
import { ExampleFace, MAY_DIFFER, hasExamples } from "../common/examples.js";

function StyleGuide() {
  const [meta, setMeta] = useState(null), [error, setError] = useState("");
  useEffect(() => { get("/api/builder/meta").then(setMeta).catch((e) => setError(e.message)); }, []);
  // The sections appear after loading, so the browser cannot jump to the address's section by itself.
  useEffect(() => { if (meta) document.getElementById(location.hash.slice(1))?.scrollIntoView(); }, [meta]);
  if (error) return html`<main><p class="error">${error}</p></main>`;
  if (!meta) return html`<main>Loading…</main>`;
  return html`<main>
    <h1>Style guide <small>What the choices of a template brief mean. ${MAY_DIFFER} You can combine them, one from each list.</small></h1>
    ${meta.guided_inputs.filter((i) => hasExamples(i.id)).map((input) => html`<section class="panel" id=${input.id} key=${input.id} data-testid="guide-section">
      <h2>${input.label}</h2>
      <div class=${`exgrid ${input.id}`}>${input.options.map((o) => html`<figure class="example" key=${o.id} data-testid="example" data-option=${o.id}>
        <${ExampleFace} input=${input.id} option=${o} /></figure>`)}</div>
    </section>`)}
  </main>`;
}

render(html`<${StyleGuide} />`, document.getElementById("app"));
