import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get } from "../builder/api.js";
import { Upload } from "./upload.js";
import { Grid, TagFilter } from "./grid.js";
import { Panel } from "./panel.js";

function App() {
  const [items, setItems] = useState(null);
  const [tags, setTags] = useState([]);
  const [active, setActive] = useState([]);
  const [showRetired, setShowRetired] = useState(true);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");

  const load = () => Promise.all([get("/api/references?include_retired=true"), get("/api/references/tags")])
    .then(([l, t]) => { setItems(l); setTags(t); }).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const toggle = (t) => setActive(active.includes(t) ? active.filter((x) => x !== t) : [...active, t]);
  const shown = (items || []).filter((r) => (showRetired || r.status !== "retired") && active.every((t) => r.tags.includes(t)));

  return html`<main class="wide">
    <h1>References <small>Scouted ads to start templates from. Saved once, reused every time.</small></h1>
    ${error && html`<p class="error" role="alert">${error}</p>`}
    <${Upload} onChanged=${load} />
    <div class=${selected ? "reflayout open" : "reflayout"}>
      <section class="panel"><div class="row-head"><h2>Library</h2>
        <label><input type="checkbox" checked=${showRetired} onChange=${(e) => setShowRetired(e.target.checked)} /> Show retired</label></div>
        <${TagFilter} tags=${tags} active=${active} onToggle=${toggle} />
        ${items === null ? html`<p>Loading…</p>` : shown.length === 0
          ? html`<p class="hint">${items.length ? "Nothing matches." : "No references yet. Choose some images above."}</p>`
          : html`<${Grid} items=${shown} selectedId=${selected} onSelect=${(r) => setSelected(r.id)} />`}
      </section>
      ${selected && html`<${Panel} id=${selected} tagSuggestions=${tags} onChanged=${load} onClose=${() => setSelected(null)} />`}
    </div>
  </main>`;
}
render(html`<${App} />`, document.getElementById("app"));
