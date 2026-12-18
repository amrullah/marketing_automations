// Pure layout maths for dragging, resizing and nudging (ADR 0006). All values are canvas px (1080 x 1350).
// A "rect" is {x, y, w, h} as measured in the preview. Settings are plain objects; every function returns a new one.

export const CANVAS = { w: 1080, h: 1350 };
export const DEFAULT_AIDS = { snap_px: 8, nudge_px: 1, nudge_shift_px: 10, min_box_px: 40, safe_margin_px: 40 };
export const FONT_RANGE = [6, 400];

const clone = (o) => JSON.parse(JSON.stringify(o));
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export const kindOf = (slot) => (slot === "product_image" ? "image" : slot === "logo" ? "logo" : "text");

const box = (s, slot) => ({ dx: 0, dy: 0, w: null, h: null, ...(s.layout?.[slot] || {}) });

// Moves an element by (dx, dy) canvas px.
export function moveBy(settings, slot, dx, dy) {
  const s = clone(settings);
  const kind = kindOf(slot);
  if (kind === "text") { s.layout = s.layout || {}; const b = box(s, slot); s.layout[slot] = { ...b, dx: Math.round(b.dx + dx), dy: Math.round(b.dy + dy) }; }
  else { const o = kind === "image" ? s.product_image : s.logo; o.offset_x = Math.round((o.offset_x || 0) + dx); o.offset_y = Math.round((o.offset_y || 0) + dy); }
  return s;
}

// Snaps a moving rect to the canvas and the other rects. `xs`/`ys` are the edges that may snap.
// Returns the extra shift to apply and the guide lines that explain it.
export function snapMove(rect, others, snap, xs = ["l", "c", "r"], ys = ["t", "m", "b"]) {
  const tx = [0, CANVAS.w / 2, CANVAS.w], ty = [0, CANVAS.h / 2, CANVAS.h];
  for (const o of others) { tx.push(o.x, o.x + o.w / 2, o.x + o.w); ty.push(o.y, o.y + o.h / 2, o.y + o.h); }
  const mine = { l: rect.x, c: rect.x + rect.w / 2, r: rect.x + rect.w, t: rect.y, m: rect.y + rect.h / 2, b: rect.y + rect.h };
  const best = (keys, targets) => {
    let out = null;
    for (const k of keys) for (const t of targets) {
      const d = t - mine[k];
      if (Math.abs(d) <= snap && (!out || Math.abs(d) < Math.abs(out.d))) out = { d, at: t };
    }
    return out;
  };
  const bx = best(xs, tx), by = best(ys, ty);
  return { dx: bx ? bx.d : 0, dy: by ? by.d : 0, guides: [...(bx ? [{ axis: "x", at: bx.at }] : []), ...(by ? [{ axis: "y", at: by.at }] : [])] };
}

// Which sides a handle drags: n s e w ne nw se sw.
const sides = (h) => ({ n: h.includes("n"), s: h.includes("s"), e: h.includes("e"), w: h.includes("w") });

// New rect after dragging `handle` by (dx, dy). Free for text boxes; proportional for image and logo.
export function resizeRect(rect, handle, dx, dy, { proportional, minBox }) {
  const f = sides(handle);
  let { x, y, w, h } = rect;
  if (proportional) {
    const rw = f.e ? (w + dx) / w : f.w ? (w - dx) / w : null, rh = f.s ? (h + dy) / h : f.n ? (h - dy) / h : null;
    const k = Math.max(minBox / Math.min(w, h), rw != null && rh != null ? (rw + rh) / 2 : (rw ?? rh));
    const nw = w * k, nh = h * k;
    if (f.w) x = rect.x + w - nw; else if (!f.e) x = rect.x + (w - nw) / 2;
    if (f.n) y = rect.y + h - nh; else if (!f.s) y = rect.y + (h - nh) / 2;
    return { x, y, w: nw, h: nh };
  }
  if (f.e) w = Math.max(minBox, w + dx);
  if (f.w) { const nw = Math.max(minBox, w - dx); x = rect.x + w - nw; w = nw; }
  if (f.s) h = Math.max(minBox, h + dy);
  if (f.n) { const nh = Math.max(minBox, h - dy); y = rect.y + h - nh; h = nh; }
  return { x, y, w, h };
}

// Applies a resize to the settings. `start` is the rect and font size when the gesture began; `next` the new rect.
export function applyResize(settings, slot, handle, start, next, startSettings) {
  const s = clone(startSettings || settings);
  const kind = kindOf(slot);
  const f = sides(handle);
  if (kind === "text") {
    const b = box(s, slot);
    const corner = (f.e || f.w) && (f.n || f.s);
    const sl = s.slots[slot] = { ...(s.slots[slot] || {}) };
    const font = clamp(Math.round(corner ? start.fontSize * (next.w / start.w) : start.fontSize), FONT_RANGE[0], FONT_RANGE[1]);
    sl.fit = "fixed"; sl.max_size = font; sl.min_size = font;
    const out = { ...b, dx: Math.round(b.dx + (next.x - start.x)), dy: Math.round(b.dy + (next.y - start.y)) };
    if (f.e || f.w || corner) out.w = Math.round(next.w);
    if (f.n || f.s || corner) out.h = Math.round(next.h);
    s.layout = { ...(s.layout || {}), [slot]: out };
    return s;
  }
  // image / logo: size from the proportional factor; position keeps the anchored side where it was
  const k = next.w / start.w;
  const cx = (next.x + next.w / 2) - (start.x + start.w / 2), cy = (next.y + next.h / 2) - (start.y + start.h / 2);
  if (kind === "image") {
    const p = s.product_image;
    const scale = clamp(Math.round((p.scale ?? 1) * k * 100) / 100, 0.3, 2);
    p.scale = scale;
    p.offset_x = Math.round((p.offset_x || 0) + cx); p.offset_y = Math.round((p.offset_y || 0) + cy);
  } else {
    const l = s.logo;
    l.height = clamp(Math.round(l.height * k), 16, 200);
  }
  return s;
}

// Warnings (information only): outside the safe margin, or overlapping another element.
export function warnings(rects, safe) {
  const out = {};
  const names = Object.keys(rects);
  for (const n of names) {
    const r = rects[n], msgs = [];
    if (r.x < safe || r.y < safe || r.x + r.w > CANVAS.w - safe || r.y + r.h > CANVAS.h - safe) msgs.push("outside the safe margin");
    for (const m of names) {
      if (m === n) continue;
      const o = rects[m];
      if (r.x < o.x + o.w && o.x < r.x + r.w && r.y < o.y + o.h && o.y < r.y + r.h) msgs.push(`overlaps ${m}`);
    }
    if (msgs.length) out[n] = msgs;
  }
  return out;
}

// The settings for a text slot switching between fixed and shrink-to-fit.
export function setFit(settings, slot, fit, fontSize) {
  const s = clone(settings);
  const sl = s.slots[slot] = { ...(s.slots[slot] || {}) };
  const max = fontSize ?? sl.max_size ?? 48;
  sl.fit = fit;
  if (fit === "fixed") { sl.max_size = max; sl.min_size = max; }
  else sl.min_size = Math.max(6, Math.floor((sl.max_size ?? max) / 2));
  return s;
}
