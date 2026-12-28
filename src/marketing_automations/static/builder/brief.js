// The rules of the guided form (ADR 0013 #1, #7, #8). No markup: every function takes a form and returns a new one.
//
// A form: { style, ref, tags, removed, inputs, fromTag, prompt, dismissed, choices, notice }
//   ref       the library reference {id, name}, or null
//   tags      all tags of the reference; `removed` are those the owner took out
//   inputs    {input: option}; an input left to the AI is absent
//   fromTag   {input: tag} for the inputs that a tag pre-selected, so not set by the owner
//   dismissed wordings the owner does not want to hear about again in this brief

export const DECIDE = "Let the AI decide";

export const emptyForm = (meta) => ({
  style: "minimal_product", ref: null, tags: [], removed: [], inputs: {}, fromTag: {}, prompt: "", dismissed: [],
  choices: [meta.ai_options.template_create.default], notice: "",
});

const styleOf = (meta, id) => meta.styles.find((s) => s.id === id);
export const inputOf = (meta, id) => meta.guided_inputs.find((i) => i.id === id);
export const optionOf = (meta, input, option) => inputOf(meta, input)?.options.find((o) => o.id === option);
// Main focus offers only what the style contains.
export const offered = (meta, style, input) => input.options.filter((o) => !o.field || styleOf(meta, style).fields.includes(o.field));
export const styleFields = (meta, style) => styleOf(meta, style).fields.map((k) => meta.fields.find((f) => f.key === k).label);

const without = (obj, key) => { const { [key]: _, ...rest } = obj; return rest; };

function match(meta, form, tag) {
  const word = tag.toLowerCase().trim().replace(/\s+/g, " ");
  for (const input of meta.guided_inputs) {
    const option = offered(meta, form.style, input).find((o) => o.tags.includes(word));
    if (option) return [input.id, option.id];
  }
  return null;
}

function preselect(meta, form, tag) {   // never replaces an input that is set
  const found = match(meta, form, tag);
  if (!found || form.inputs[found[0]]) return form;
  return { ...form, inputs: { ...form.inputs, [found[0]]: found[1] }, fromTag: { ...form.fromTag, [found[0]]: tag } };
}

// Another reference (or none) replaces the tags and keeps what the owner set.
export function withReference(meta, form, ref, tags = ref?.tags || []) {
  const inputs = Object.fromEntries(Object.entries(form.inputs).filter(([k]) => !form.fromTag[k]));
  const sorted = [...tags].sort();
  return sorted.reduce((f, t) => preselect(meta, f, t), { ...form, ref, tags: sorted, removed: [], inputs, fromTag: {} });
}

export function removeTag(form, tag) {
  const input = Object.keys(form.fromTag).find((k) => form.fromTag[k] === tag);
  const next = { ...form, removed: [...form.removed, tag] };
  return input ? { ...next, inputs: without(form.inputs, input), fromTag: without(form.fromTag, input) } : next;
}

export const putBack = (meta, form, tag) => preselect(meta, { ...form, removed: form.removed.filter((t) => t !== tag) }, tag);

export function setInput(form, input, option) {
  if (!option && form.fromTag[input]) return removeTag(form, form.fromTag[input]);
  const next = { ...form, fromTag: without(form.fromTag, input), notice: input === "focus" ? "" : form.notice };
  return { ...next, inputs: option ? { ...form.inputs, [input]: option } : without(form.inputs, input) };
}

export function setStyle(meta, form, style) {
  const next = { ...form, style, notice: "" }, focus = form.inputs.focus;
  if (!focus || offered(meta, style, inputOf(meta, "focus")).some((o) => o.id === focus)) return next;
  return { ...next, inputs: without(form.inputs, "focus"), fromTag: without(form.fromTag, "focus"),
    notice: `This style has no ${optionOf(meta, "focus", focus).label.toLowerCase()}, so the main focus is back to “${DECIDE}”.` };
}

// A fix changes the text, and may set an input. `ask` confirms replacing what the owner set.
export function applyFix(meta, form, fix, ask) {
  let next = { ...form, prompt: fix.text };
  for (const [input, option] of Object.entries(fix.sets)) {
    const now = form.inputs[input], label = (o) => optionOf(meta, input, o)?.label || o;
    if (now === option) continue;
    if (now && !form.fromTag[input] && !ask(`${inputOf(meta, input).label} is set to “${label(now)}”. Change it to “${label(option)}”?`)) continue;
    next = setInput(next, input, option);
  }
  return next;
}

export const chips = (form) => form.tags.filter((t) => !form.removed.includes(t) && !Object.values(form.fromTag).includes(t));
export const usedTags = (form) => form.tags.filter((t) => !form.removed.includes(t));

// What a round sends. The brief itself adds the style, name and reference.
export const roundBody = (form) => ({ inputs: form.inputs, tags_used: usedTags(form), tags_removed: form.removed, prompt: form.prompt, choices: form.choices });

// An earlier round's inputs, tags and free text in the form.
export function withRound(meta, form, round) {
  const tags = [...new Set([...round.tags_used, ...round.tags_removed])].sort();
  const fromTag = {};
  for (const tag of [...round.tags_used].sort()) {
    const found = match(meta, form, tag);
    if (found && round.inputs[found[0]] === found[1] && !fromTag[found[0]]) fromTag[found[0]] = tag;
  }
  return { ...form, tags, removed: round.tags_removed, inputs: round.inputs, fromTag, prompt: round.prompt, notice: "" };
}

export function formOfBrief(meta, brief) {
  const round = brief.rounds.at(-1), seen = new Map();
  for (const d of brief.drafts) if (d.round === round.number) seen.set(`${d.model} ${d.effort}`, { model: d.model, effort: d.effort });
  const base = { ...emptyForm(meta), style: brief.style, ref: brief.reference_id ? { id: brief.reference_id } : null };
  return { ...withRound(meta, base, round), choices: [...seen.values()].slice(0, 3) };
}

export function summary(meta, round) {
  const parts = Object.entries(round.inputs).map(([k, v]) => `${inputOf(meta, k)?.label || k}: ${optionOf(meta, k, v)?.label || v}`);
  const themes = round.tags_used.length ? [`Tags: ${round.tags_used.join(", ")}`] : [];
  return [...parts, ...themes, ...(round.prompt.trim() ? [`“${round.prompt.trim()}”`] : [])].join(" · ");
}

// ---- kept in this browser until sent (ADR 0013 #8): one entry for a new brief ("new"), one per existing brief
const key = (id) => `template-brief:${id}`;
export function loadForm(meta, id) {
  try {
    const form = JSON.parse(localStorage.getItem(key(id)));
    if (!form || !styleOf(meta, form.style)) return null;
    // An option that a newer version no longer has would be refused.
    const inputs = Object.fromEntries(Object.entries(form.inputs).filter(([k, v]) => optionOf(meta, k, v)));
    return { ...emptyForm(meta), ...form, inputs };
  } catch { return null; }
}
export function saveForm(id, form) { try { localStorage.setItem(key(id), JSON.stringify(form)); } catch { /* full or blocked: only the copy is lost */ } }
export function dropForm(id) { try { localStorage.removeItem(key(id)); } catch { /* as above */ } }
export const worthKeeping = (meta, form) => !!(form.ref || form.prompt.trim() || form.name || Object.keys(form.inputs).length || form.style !== emptyForm(meta).style);
