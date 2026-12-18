import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";

// One sandboxed iframe (no same-origin access). The server compiles the document; the browser only displays it.
// `load` fetches the HTML; it runs again, debounced ~150 ms, whenever `deps` change. Shared by Template Builder and Generate.
export function Frame({ load, deps, width, title, testid, overlay }) {
  const [doc, setDoc] = useState("");
  const [err, setErr] = useState("");
  const timer = useRef(null);
  useEffect(() => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try { setDoc(await load()); setErr(""); }
      catch (e) { setErr(e.message); }
    }, 150);
    return () => clearTimeout(timer.current);
  }, deps);
  const k = width / 1080;
  return html`<div class="frame" style=${`width:${width}px;height:${1350 * k}px`}>
    ${err ? html`<p class="error">${err}</p>`
      : html`<iframe data-testid=${testid} sandbox="allow-scripts" srcdoc=${doc} title=${title} style=${`width:1080px;height:1350px;transform:scale(${k});transform-origin:0 0`}></iframe>`}${overlay}</div>`;
}
