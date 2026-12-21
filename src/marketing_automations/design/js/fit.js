// Shrink-to-fit: every [data-fit] element has a fixed-size box in CSS. Starting at
// data-max-size, reduce the font size until the text fits, never going below data-min-size.
// Returns one result per element so the renderer can fail the render if text still overflows.
window.fitText = function () {
  const fits = (el) =>
    el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1;
  const results = [];
  document.querySelectorAll("[data-fit]").forEach((el) => {
    const max = parseFloat(el.dataset.maxSize);
    const min = parseFloat(el.dataset.minSize);
    let size = max;
    el.style.fontSize = size + "px";
    while (!fits(el) && size > min) {
      size -= 1;
      el.style.fontSize = size + "px";
    }
    results.push({ name: el.dataset.fit, fits: fits(el), fontSize: size });
  });
  return results;
};

// Contrast check (warning only). For each text slot: computed text colour against the first solid
// background behind it. Text over an image or gradient is reported as "unknown".
window.checkContrast = function () {
  const ctx = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const parse = (css) => {
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = "#000";
    ctx.fillStyle = css;
    ctx.fillRect(0, 0, 1, 1);
    const d = ctx.getImageData(0, 0, 1, 1).data;
    return { r: d[0], g: d[1], b: d[2], a: d[3] / 255 };
  };
  const lin = (c) => { const s = c / 255; return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const overlaps = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
  const results = [];
  document.querySelectorAll("[data-fit]").forEach((el) => {
    const name = el.dataset.fit;
    const cs = getComputedStyle(el);
    const size = parseFloat(cs.fontSize);
    const required = size >= 24 ? 3 : 4.5;
    const fg = parse(cs.color);
    const box = el.getBoundingClientRect();
    let unknown = false, bg = null;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (s.backgroundImage !== "none") { unknown = true; break; }
      const c = parse(s.backgroundColor);
      if (c.a >= 0.99) { bg = c; break; }
      if (c.a > 0) { unknown = true; break; }
    }
    if (!unknown) {
      for (const img of document.images) {
        if (!img.contains(el) && !img.parentElement.contains(el) && overlaps(box, img.getBoundingClientRect())) {
          // an image sits over/under this text: background is not a flat colour
          if (!(bg && img.parentElement && img.parentElement.contains(el))) unknown = true;
        }
      }
    }
    if (unknown) { results.push({ name, status: "unknown", ratio: null, required, fontSize: size }); return; }
    bg = bg || { r: 255, g: 255, b: 255, a: 1 };
    const r = ratio(fg, bg);
    results.push({ name, status: r >= required ? "ok" : "low", ratio: Math.round(r * 100) / 100, required, fontSize: size });
  });
  return results;
};
