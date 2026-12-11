import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";

const clamp = (v) => Math.min(1, Math.max(0, v));
const hex2 = (n) => n.toString(16).padStart(2, "0").toUpperCase();

function Box({ box, cls, label }) {
  if (!box) return null;
  const [x0, y0, x1, y1] = box;
  return html`<div class=${`cropbox ${cls}`} style=${`left:${x0 * 100}%;top:${y0 * 100}%;width:${(x1 - x0) * 100}%;height:${(y1 - y0) * 100}%`}>
    <span>${label}</span></div>`;
}

/**
 * The reference image with three tools:
 *  - "pick": eyedropper. Averages a 3x3 pixel area of the shown image (smooths JPEG noise).
 *  - "crop": draw the colour area. Colours are pulled out again from that area only.
 *  - "textcrop": draw the text area. Only that part is sent to "Suggest a font".
 * Boxes are normalised [x0, y0, x1, y1] in 0..1, the same convention the server uses.
 */
export function ReferenceImage({ url, tool, crop, fontCrop, onPick, onCrop, onFontCrop }) {
  const img = useRef(null);
  const canvas = useRef(null);
  const [drag, setDrag] = useState(null);

  useEffect(() => {   // an offscreen copy for the eyedropper (same-origin /media URL, so it is readable)
    canvas.current = null;
    const i = new Image();
    i.onload = () => {
      const c = document.createElement("canvas"); c.width = i.naturalWidth; c.height = i.naturalHeight;
      c.getContext("2d", { willReadFrequently: true }).drawImage(i, 0, 0); canvas.current = c;
    };
    i.src = url;
  }, [url]);

  const at = (e) => { const r = img.current.getBoundingClientRect(); return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)]; };

  function pick(x, y) {
    const c = canvas.current; if (!c) return;
    const px = Math.min(c.width - 1, Math.floor(x * c.width)), py = Math.min(c.height - 1, Math.floor(y * c.height));
    const sx = Math.max(0, px - 1), sy = Math.max(0, py - 1);
    const d = c.getContext("2d").getImageData(sx, sy, Math.min(3, c.width - sx), Math.min(3, c.height - sy)).data;
    let r = 0, g = 0, b = 0, n = 0;
    for (let k = 0; k < d.length; k += 4) { if (d[k + 3] < 128) continue; r += d[k]; g += d[k + 1]; b += d[k + 2]; n++; }
    if (n) onPick(`#${hex2(Math.round(r / n))}${hex2(Math.round(g / n))}${hex2(Math.round(b / n))}`);
  }

  const down = (e) => {
    e.preventDefault();
    const [x, y] = at(e);
    if (tool === "pick") return pick(x, y);
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag([x, y, x, y]);
  };
  const move = (e) => { if (drag) { const [x, y] = at(e); setDrag([drag[0], drag[1], x, y]); } };
  const up = () => {
    if (!drag) return;
    const box = [Math.min(drag[0], drag[2]), Math.min(drag[1], drag[3]), Math.max(drag[0], drag[2]), Math.max(drag[1], drag[3])];
    setDrag(null);
    if (box[2] - box[0] < 0.02 || box[3] - box[1] < 0.02) return;  // a click, not a box
    (tool === "crop" ? onCrop : onFontCrop)(box.map((v) => Math.round(v * 10000) / 10000));
  };
  const live = drag && [Math.min(drag[0], drag[2]), Math.min(drag[1], drag[3]), Math.max(drag[0], drag[2]), Math.max(drag[1], drag[3])];

  return html`<div class=${`refwrap ${tool}`} onPointerDown=${down} onPointerMove=${move} onPointerUp=${up}>
    <img ref=${img} src=${url} alt="Reference image" draggable="false" />
    <${Box} box=${crop} cls="" label="Colour area" />
    <${Box} box=${fontCrop} cls="text" label="Text area" />
    <${Box} box=${live} cls=${tool === "textcrop" ? "text" : ""} label=${tool === "textcrop" ? "Text area" : "Colour area"} />
  </div>`;
}
