import { html, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import "../vendor/cropper-2.3.1.esm.min.js";  // registers the <cropper-*> elements

const EDGES = ["n", "e", "s", "w", "ne", "nw", "se", "sw"];
const TEMPLATE = `<cropper-image alt="The image to crop" initial-fit="contain" min-fit="contain" scalable></cropper-image>
  <cropper-shade hidden></cropper-shade>
  <cropper-handle action="select" plain></cropper-handle>
  <cropper-selection initial-coverage="0.8" movable resizable precise outlined>
    <cropper-grid role="grid" covered></cropper-grid>
    <cropper-handle action="move" theme-color="rgba(255, 255, 255, 0.15)"></cropper-handle>
    ${EDGES.map((e) => `<cropper-handle action="${e}-resize"></cropper-handle>`).join("")}
  </cropper-selection>`;

const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

// A free-form crop box over the picture (ADR 0010 #1). `width` and `height` are the size on screen.
// `box.current` becomes a function that returns the box as fractions of the picture, or null.
export function CropArea({ url, width, height, box }) {
  const host = useRef(null);
  useEffect(() => {
    const canvas = document.createElement("cropper-canvas");
    canvas.setAttribute("background", "");
    canvas.style.cssText = `width:${width}px;height:${height}px;min-width:0;min-height:0`;
    canvas.innerHTML = TEMPLATE;
    const image = canvas.querySelector("cropper-image"), selection = canvas.querySelector("cropper-selection");
    image.setAttribute("src", url);

    const imageRect = () => {
      const c = canvas.getBoundingClientRect(), r = image.getBoundingClientRect();
      return { x: r.left - c.left, y: r.top - c.top, width: r.width, height: r.height };
    };
    // The visible part of the picture: the box may not leave it.
    const bounds = () => {
      const r = imageRect();
      return { left: Math.max(0, r.x), top: Math.max(0, r.y), right: Math.min(width, r.x + r.width), bottom: Math.min(height, r.y + r.height) };
    };
    const keepInside = (s) => {
      const b = bounds();
      if (s.width === selection.width && s.height === selection.height) {  // moved, not resized: keep the size
        return { ...s, x: clamp(s.x, b.left, Math.max(b.left, b.right - s.width)), y: clamp(s.y, b.top, Math.max(b.top, b.bottom - s.height)) };
      }
      const x = clamp(s.x, b.left, b.right), y = clamp(s.y, b.top, b.bottom);
      return { x, y, width: clamp(s.x + s.width, b.left, b.right) - x, height: clamp(s.y + s.height, b.top, b.bottom) - y };
    };
    const onChange = (e) => {
      const s = e.detail, k = keepInside(s);
      if (["x", "y", "width", "height"].every((p) => Math.abs(k[p] - s[p]) < 0.01)) return;
      e.preventDefault();
      selection.$change(k.x, k.y, k.width, k.height);
    };
    selection.addEventListener("change", onChange);

    host.current.append(canvas);
    box.current = () => {
      if (selection.hidden || !selection.width || !selection.height) return null;
      const r = imageRect();
      return { x: (selection.x - r.x) / r.width, y: (selection.y - r.y) / r.height, width: selection.width / r.width, height: selection.height / r.height };
    };
    return () => { box.current = null; canvas.remove(); };
  }, [url, width, height]);
  return html`<div ref=${host}></div>`;
}
