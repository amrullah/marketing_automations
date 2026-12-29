// The guided form (ADR 0013), on the start page and beside the rounds of a brief. Its rules live in brief.js.
import { html, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { post } from "./api.js";
import { ChoicePicker, BlockedModels } from "./choice.js";
import { ExamplesDialog, hasExamples } from "../common/examples.js";
import { DECIDE, applyFix, chips, offered, optionOf, putBack, removeTag, setInput, setStyle, styleFields, usedTags } from "./brief.js";

const CHECK_MS = 350;

// The request text and the wording findings, asked for shortly after the form stops changing.
function useCheck(form, referenceId) {
  const [result, setResult] = useState(null);
  const body = { style: form.style, inputs: form.inputs, tags: usedTags(form), prompt: form.prompt, reference_id: referenceId };
  const wanted = JSON.stringify(body);
  useEffect(() => {
    let gone = false;
    const timer = setTimeout(async () => {
      const out = await post("/api/builder/templates/drafts/check", body).catch(() => null);
      if (!gone) setResult(out && { ...out, wanted });
    }, CHECK_MS);
    return () => { gone = true; clearTimeout(timer); };
  }, [wanted]);
  return { ...(result || { findings: [], request_text: "" }), fresh: result?.wanted === wanted };
}

function GuidedInput({ meta, form, input, setForm }) {
  const value = form.inputs[input.id] || "", tag = form.fromTag[input.id];
  const help = optionOf(meta, input.id, value)?.help || input.help;
  const [examples, setExamples] = useState(false), link = useRef();
  const choose = (option) => setForm(setInput(form, input.id, option));
  return html`<div class="ginput"><label>${input.label}
      <select aria-label=${input.label} data-testid=${`input-${input.id}`} value=${value} onChange=${(e) => choose(e.target.value)}>
        <option value="" selected=${!value}>${DECIDE}</option>
        ${offered(meta, form.style, input).map((o) => html`<option value=${o.id} title=${o.help} selected=${o.id === value}>${o.label}</option>`)}
      </select></label>
    ${hasExamples(input.id) && html`<button type="button" class="link seeexamples" ref=${link} aria-label=${`See examples of ${input.label}`} data-testid=${`input-${input.id}-examples`} onClick=${() => setExamples(true)}>See examples</button>`}
    ${examples && html`<${ExamplesDialog} input=${input} value=${value} decide=${DECIDE} onPick=${choose} onClose=${() => { setExamples(false); link.current.focus(); }} />`}
    ${tag && html`<p class="hint" data-testid=${`input-${input.id}-source`}>From the reference tag “${tag}”${" "}<button type="button" class="link" data-testid=${`input-${input.id}-remove`} onClick=${() => setForm(removeTag(form, tag))}>Remove</button></p>`}
    ${help && html`<p class="hint">${help}</p>`}
    ${input.id === "focus" && form.notice && html`<p class="warn" data-testid="focus-reset">${form.notice}</p>`}</div>`;
}

function Tags({ meta, form, setForm }) {
  if (!form.tags.length) return null;
  return html`<div><h3>Tags from the reference <small>hints for the AI; removing one here doesn't change the reference</small></h3>
    <div class="chips">
      ${chips(form).map((t) => html`<span class="chip" data-testid="tag-chip" key=${t}>${t} <button type="button" class="link" aria-label=${`Remove the tag ${t}`} onClick=${() => setForm(removeTag(form, t))}>×</button></span>`)}
      ${form.removed.map((t) => html`<span class="chip off" data-testid="tag-removed" key=${`x-${t}`}><s>${t}</s> <button type="button" class="link" aria-label=${`Put the tag ${t} back`} onClick=${() => setForm(putBack(meta, form, t))}>Put back</button></span>`)}
    </div></div>`;
}

function Findings({ meta, form, setForm, check }) {
  const shown = check.findings.filter((f) => !form.dismissed.includes(f.wording.toLowerCase()));
  if (!shown.length) return null;
  return html`<ul class="findings" aria-label="Wording that tends to give poor results">${shown.map((f) => html`<li data-testid="finding" key=${`${f.start}-${f.wording}`}>
    <mark>${f.wording}</mark> ${f.reason}
    <span><button type="button" class="secondary" data-testid="finding-fix" disabled=${!check.fresh} onClick=${() => setForm(applyFix(meta, form, f.fix, (q) => confirm(q)))}>${f.fix.label}</button>
      <button type="button" class="link" data-testid="finding-dismiss" onClick=${() => setForm({ ...form, dismissed: [...form.dismissed, f.wording.toLowerCase()] })}>Dismiss</button></span></li>`)}</ul>`;
}

function Models({ meta, form, setForm, withImage }) {
  const { models } = meta.ai_options.template_create, choices = form.choices;
  const set = (list) => setForm({ ...form, choices: list });
  return html`<fieldset><legend>Models (up to three, compared side by side)</legend>
    ${choices.map((c, i) => html`<div class="choice-row" data-testid="choice-row" key=${i}>
      <${ChoicePicker} options=${models} value=${c} onChange=${(v) => set(choices.map((x, j) => (j === i ? v : x)))} label=${`Draft ${i + 1}`} testid="choice" withImage=${withImage} />
      ${choices.length > 1 && html`<button type="button" class="link" data-testid="remove-choice" onClick=${() => set(choices.filter((_, j) => j !== i))}>Remove</button>`}
    </div>`)}
    ${choices.length < 3 && html`<button type="button" class="link" data-testid="add-choice" onClick=${() => set([...choices, choices.at(-1)])}>+ Compare with another model</button>`}
    <${BlockedModels} options=${models} withImage=${withImage} />
  </fieldset>`;
}

// `referenceId` is null for a text start. `locked`: the style belongs to the brief. `children` is the reference picker.
export function BriefForm({ meta, form, setForm, referenceId, fromReference, locked, children }) {
  const check = useCheck(form, referenceId);
  return html`<div class="briefform">
    <label>Style <select aria-label="Style" disabled=${locked} value=${form.style} onChange=${(e) => setForm(setStyle(meta, form, e.target.value))}>
      ${meta.styles.map((s) => html`<option value=${s.id} selected=${s.id === form.style}>${s.label}</option>`)}</select></label>
    <p class="hint" data-testid="style-fields">Always includes: ${styleFields(meta, form.style).join(", ")}.</p>
    ${children}
    <p class="hint">Not sure what an option means? <a href="/style-guide" target="_blank" rel="noopener" data-testid="style-guide-link">Open the Style guide ↗</a></p>
    <div class="ginputs">${meta.guided_inputs.map((i) => html`<${GuidedInput} key=${i.id} meta=${meta} form=${form} input=${i} setForm=${setForm} />`)}</div>
    <${Tags} meta=${meta} form=${form} setForm=${setForm} />
    <label>${fromReference ? "Anything to add? (optional)" : "Describe the design (optional if you chose something above)"}
      <textarea rows="3" value=${form.prompt} onInput=${(e) => setForm({ ...form, prompt: e.target.value })}
        placeholder="e.g. A calm, premium look with the product centred and a soft shadow"></textarea></label>
    <${Findings} meta=${meta} form=${form} setForm=${setForm} check=${check} />
    <details><summary>See what the AI is asked</summary>
      <p class="hint">Built from your choices, so change it there. The general design rules are sent along and not shown.</p>
      <pre class="airequest" data-testid="ai-request">${check.request_text}</pre></details>
    <${Models} meta=${meta} form=${form} setForm=${setForm} withImage=${fromReference} />
  </div>`;
}
