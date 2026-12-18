import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { moveBy, snapMove, resizeRect, applyResize, warnings, kindOf } from "./layout.js";

const HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
const POS = { n: [50, 0], s: [50, 100], e: [100, 50], w: [0, 50], nw: [0, 0], ne: [100, 0], sw: [0, 100], se: [100, 100] };
const editable = (t) => t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);

// Selection boxes, resize handles, snap guides and warnings drawn over the sandboxed preview (ADR 0006).
// `rects` are measured in the preview; during a gesture the moving element's rect is computed here instead.
export function Overlay({ rects, settings, aids, onLive, onCommit, onNudge }) {
  const root = useRef(null);
  const [selected, setSelected] = useState(null);
  const [live, setLive] = useState({});
  const [guides, setGuides] = useState([]);
  const latest = useRef(settings);
  latest.current = settings;
  const dragging = useRef(false);

  useEffect(() => { if (!dragging.current) setLive({}); }, [rects]);

  const rectOf = (slot) => live[slot] || rects[slot];
  const scale = () => (root.current ? root.current.getBoundingClientRect().width / 1080 : 1);

  const begin = (e, slot, handle) => {
    e.stopPropagation(); e.preventDefault();
    setSelected(slot);
    const k = scale(), kind = kindOf(slot), startRect = { ...rectOf(slot) };
    const start = { ...startRect, fontSize: rects[slot]?.fontSize || 16 };
    const base = latest.current, x0 = e.clientX, y0 = e.clientY;
    const others = Object.keys(rects).filter((n) => n !== slot).map(rectOf);
    let last = null;
    dragging.current = true;
    const move = (ev) => {
      let dx = (ev.clientX - x0) / k, dy = (ev.clientY - y0) / k;
      if (!handle) {
        // snap only along an axis the pointer actually moved on, so a vertical drag never shifts x
        const s = snapMove({ ...startRect, x: startRect.x + dx, y: startRect.y + dy }, others, aids.snap_px,
          Math.abs(dx) < 0.5 ? [] : undefined, Math.abs(dy) < 0.5 ? [] : undefined);
        dx += s.dx; dy += s.dy; setGuides(s.guides);
        last = moveBy(base, slot, dx, dy);
        setLive({ [slot]: { ...startRect, x: startRect.x + dx, y: startRect.y + dy } });
      } else {
        const opts = { proportional: kind !== "text", minBox: aids.min_box_px };
        let next = resizeRect(startRect, handle, dx, dy, opts);
        if (!opts.proportional) {
          const s = snapMove(next, others, aids.snap_px, handle.includes("e") ? ["r"] : handle.includes("w") ? ["l"] : [],
            handle.includes("s") ? ["b"] : handle.includes("n") ? ["t"] : []);
          next = resizeRect(startRect, handle, dx + s.dx, dy + s.dy, opts); setGuides(s.guides);
        }
        last = applyResize(base, slot, handle, start, next, base);
        setLive({ [slot]: next });
      }
      onLive(last);
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      dragging.current = false; setGuides([]);
      if (last) onCommit(last); else setLive({});
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  };

  useEffect(() => {
    const key = (e) => {
      const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!d || !selected || !rects[selected] || editable(e.target) || e.metaKey || e.ctrlKey || e.altKey) return;
      e.preventDefault();
      const step = e.shiftKey ? aids.nudge_shift_px : aids.nudge_px;
      const next = moveBy(latest.current, selected, d[0] * step, d[1] * step);
      latest.current = next;
      const r = rectOf(selected);
      setLive({ ...live, [selected]: { ...r, x: r.x + d[0] * step, y: r.y + d[1] * step } });
      onNudge(next);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  const k = scale();
  const shown = Object.fromEntries(Object.keys(rects).map((n) => [n, rectOf(n)]));
  const warn = warnings(shown, aids.safe_margin_px);
  const order = Object.keys(shown).sort((a, b) => shown[b].w * shown[b].h - shown[a].w * shown[a].h);
  return html`<div class="overlay" ref=${root} data-testid="overlay" onPointerDown=${() => setSelected(null)}>
    ${order.map((slot) => { const r = shown[slot]; return html`<div class=${`ovbox${slot === selected ? " sel" : ""}`} data-testid=${`overlay-${slot}`}
        style=${`left:${r.x * k}px;top:${r.y * k}px;width:${r.w * k}px;height:${r.h * k}px`}
        onPointerDown=${(e) => begin(e, slot, null)}>
        ${warn[slot] && html`<span class="ovwarn" data-testid=${`warning-${slot}`} title=${warn[slot].join("; ")}>⚠</span>`}
        ${slot === selected && HANDLES.map((h) => html`<span class="ovhandle" data-testid=${`handle-${slot}-${h}`}
          style=${`left:${POS[h][0]}%;top:${POS[h][1]}%`} onPointerDown=${(e) => begin(e, slot, h)}></span>`)}
      </div>`; })}
    ${guides.map((g) => html`<div class=${`guide ${g.axis}`} data-testid="guide-line"
      style=${g.axis === "x" ? `left:${g.at * k}px` : `top:${g.at * k}px`}></div>`)}
  </div>`;
}
