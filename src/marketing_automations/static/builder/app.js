import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get } from "./api.js";
import { List } from "./list.js";
import { Editor } from "./editor.js";

function App() {
  const [meta, setMeta] = useState(null);
  const [route, setRoute] = useState(location.hash);
  useEffect(() => { get("/api/builder/meta").then(setMeta); const f = () => setRoute(location.hash); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  if (!meta) return html`<main><p>Loading…</p></main>`;
  const m = route.match(/^#\/t\/([\w-]+)/);
  const open = (id) => { location.hash = `#/t/${id}`; };
  return m ? html`<${Editor} key=${m[1]} tid=${m[1]} meta=${meta} />` : html`<${List} meta=${meta} open=${open} />`;
}
render(html`<${App} />`, document.getElementById("app"));
