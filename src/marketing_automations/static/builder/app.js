import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get } from "./api.js";
import { List } from "./list.js";
import { Editor } from "./editor.js";
import { Drafts } from "./drafts.js";

function App() {
  const [meta, setMeta] = useState(null);
  const [route, setRoute] = useState(location.hash);
  useEffect(() => { get("/api/builder/meta").then(setMeta); const f = () => setRoute(location.hash); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  if (!meta) return html`<main><p>Loading…</p></main>`;
  const m = route.match(/^#\/t\/([\w-]+)/);
  const open = (id) => { location.hash = `#/t/${id}`; };
  const d = route.match(/^#\/d\/([\w-]+)(\/new)?/);
  if (d) return html`<${Drafts} key=${d[1]} tid=${d[1]} fresh=${!!d[2]} meta=${meta} />`;
  return m ? html`<${Editor} key=${m[1]} tid=${m[1]} meta=${meta} />` : html`<${List} meta=${meta} open=${open} />`;
}
render(html`<${App} />`, document.getElementById("app"));
