import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get } from "../builder/api.js";
import { BrandList } from "./list.js";
import { BrandEditor } from "./editor.js";

// Curated font samples: one @font-face per family (regular weight), served read-only from /fonts/.
function loadFontFaces(fonts) {
  const css = fonts.map((f) => {
    const w = f.weights.reduce((a, b) => (Math.abs(b - 400) < Math.abs(a - 400) ? b : a));
    return `@font-face{font-family:"cat-${f.id}";src:url("/fonts/${f.id}-${w}.woff2") format("woff2");font-display:swap;}`;
  }).join("\n");
  const el = document.createElement("style"); el.textContent = css; document.head.append(el);
}

function App() {
  const [meta, setMeta] = useState(null);
  const [error, setError] = useState("");
  const [route, setRoute] = useState(location.hash);
  useEffect(() => {
    get("/api/brands/meta").then((m) => { loadFontFaces(m.fonts); setMeta(m); }).catch((e) => setError(e.message));
    const f = () => setRoute(location.hash); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f);
  }, []);
  if (!meta) return html`<main><p class=${error ? "error" : ""}>${error || "Loading…"}</p></main>`;
  const m = route.match(/^#\/b\/([\w-]+)/);
  return m ? html`<${BrandEditor} key=${m[1]} bid=${m[1]} meta=${meta} />`
    : html`<${BrandList} meta=${meta} open=${(id) => { location.hash = `#/b/${id}`; }} />`;
}
render(html`<${App} />`, document.getElementById("app"));
