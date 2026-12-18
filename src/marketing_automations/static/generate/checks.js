// Instant checks (ADR 0005 #2): free, in the browser, counted in words. They warn and never block.
export const wordCount = (s) => { const t = (s || "").trim(); return t ? t.split(/\s+/).length : 0; };

const over = (label, n, limit) => (n > limit ? `${label}: ${n} words, limit ${limit} (+${n - limit})` : null);

// fields: the template's form fields. A check is skipped when the template lacks that field.
export function instantChecks(values, fields, limits) {
  const has = (k) => fields.some((f) => f.key === k);
  const perField = {};
  const hook = has("headline") && over("Hook", wordCount(values.headline), limits.hook_max_words);
  const cta = has("cta") && over("Call to action", wordCount(values.cta), limits.cta_max_words);
  if (hook) perField.headline = hook;
  if (cta) perField.cta = cta;
  const total = fields.filter((f) => f.kind === "text").reduce((n, f) => n + wordCount(values[f.key]), 0);
  return { perField, total: over("Total text", total, limits.total_max_words) };
}

// Chrome, Edge and other Chromium browsers match the generated image exactly; others may wrap lines differently.
export const isChromium = (ua = navigator.userAgent) => /(Chrome|Chromium|Edg)\//.test(ua);
