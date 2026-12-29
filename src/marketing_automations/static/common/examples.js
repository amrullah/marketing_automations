// Drawings that show what each option of a guided input means, for the form's pop-up and the Style guide page.
// Every drawing is the same small ad with one thing changed, done in CSS (examples.css). They only explain: nothing
// here is sent to the AI.
import { html, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";

export const MAY_DIFFER = "The same ad with one thing changed. The AI may draw it differently, in your brand's colours.";

// The options that have a drawing. An input that is not listed has no "See examples".
const DRAWN = {
  mood: ["calm", "opulent", "moody", "futuristic", "warm", "industrial", "playful", "energetic"],
  look: ["minimal", "editorial", "geometric", "3d"],
  background: ["plain", "gradient", "glass", "folds", "metal", "podium", "landscape"],
  light: ["even", "glow", "side", "spotlight", "streak"],
  tone: ["follow", "light", "dark"],
};

export const hasExamples = (input) => input in DRAWN;

// `colors` is the sample brand and the tone it is shown in, as in "dark-follow". The <i> elements are layers that an
// option's CSS may use.
const Ad = ({ variant = "", colors, brand }) => html`<span class=${`ad ${colors} ${variant}`} data-testid="ad" data-brand=${brand} aria-hidden="true">
  <i class="fx1"></i><i class="fx2"></i><i class="fx3"></i>
  <b class="headline" data-testid="headline">New in</b><span class="product"></span><span class="cta">Shop now</span></span>`;

function Drawing({ input, option }) {
  if (!DRAWN[input]?.includes(option)) return null;
  if (input !== "tone") return html`<span class="drawing" data-testid="drawing"><${Ad} colors="light-follow" variant=${`${input}-${option}`} /></span>`;
  return html`<span class="drawing two" data-testid="drawing">${["light", "dark"].map((brand) => html`<span key=${brand}>
    <${Ad} colors=${`${brand}-${option}`} brand=${brand} /><small>${brand === "light" ? "Light" : "Dark"} brand</small></span>`)}</span>`;
}

export const ExampleFace = ({ input, option }) => html`<${Drawing} input=${input} option=${option.id} />
  <b class="exname" data-testid="example-name">${option.label}</b><span class="exhelp" data-testid="example-help">${option.help}</span>`;

// The pop-up of one input. `value` is the chosen option, "" for `decide`. `onPick` is not called for the current one.
export function ExamplesDialog({ input, value, decide, onPick, onClose }) {
  const dialog = useRef();
  useEffect(() => {
    dialog.current.showModal();
    dialog.current.querySelector('[aria-current="true"]')?.focus();
  }, []);
  // Not left to the "close" event, which comes late enough to swallow a quick reopening.
  const shut = () => { dialog.current.close(); onClose(); };
  const pick = (id) => { shut(); if (id !== value) onPick(id); };
  const current = (id) => (id === value ? "true" : undefined);
  return html`<dialog ref=${dialog} class="examples" data-testid="examples-dialog" aria-label=${`Examples for ${input.label}`} onCancel=${(e) => { e.preventDefault(); shut(); }}>
    <div class="exhead"><h2>${input.label}</h2><button type="button" class="link" aria-label="Close" onClick=${shut}>×</button></div>
    <div class=${`exgrid ${input.id}`}>${input.options.map((o) => html`<button type="button" class="example" key=${o.id} data-testid="example" data-option=${o.id} aria-current=${current(o.id)} onClick=${() => pick(o.id)}>
      <${ExampleFace} input=${input.id} option=${o} /></button>`)}</div>
    <p><button type="button" class="secondary" data-testid="example-decide" aria-current=${current("")} onClick=${() => pick("")}>${decide}</button></p>
    <p class="hint">${MAY_DIFFER} <a href=${`/style-guide#${input.id}`} target="_blank" rel="noopener" data-testid="examples-guide">Open the Style guide ↗</a></p>
  </dialog>`;
}
