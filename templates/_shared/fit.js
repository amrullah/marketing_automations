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
