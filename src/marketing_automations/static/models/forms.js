import { html, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, put } from "../builder/api.js";
import { PRICE_FIELDS, usd } from "./shared.js";

const EFFORTS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"];
const NO_PRICE = { ...Object.fromEntries(PRICE_FIELDS.map(([k]) => [k, ""])), peak: false };
const complete = (p) => PRICE_FIELDS.every(([k]) => p[k] !== "" && Number(p[k]) >= 0);
const typed = (p) => ({ prices: Object.fromEntries(PRICE_FIELDS.map(([k]) => [k, Number(p[k])])), peak_rate: p.peak, source: "manual", source_url: null });

function PriceInputs({ price, setPrice }) {
  return html`<fieldset><legend>Price in USD per million tokens</legend>
    <p class="hint">Copy these from the provider's price page. Enter 0 for anything the provider does not charge for.</p>
    <div class="grid2">${PRICE_FIELDS.map(([k, l]) => html`<label>${l}<input type="number" min="0" step="any" data-testid=${`price-${k}`} value=${price[k]}
      onInput=${(e) => setPrice({ ...price, [k]: e.target.value })} /></label>`)}</div>
    <label class="inline"><input type="checkbox" data-testid="price-peak" checked=${price.peak} onChange=${(e) => setPrice({ ...price, peak: e.target.checked })} />
      This provider charges less at some hours (enter the higher price)</label></fieldset>`;
}

export function PriceForm({ model, onSaved }) {
  const [price, setPrice] = useState(NO_PRICE);
  const [error, setError] = useState("");
  const save = async () => {
    try { await post("/api/ai/prices", [{ ...typed(price), model_id: model.id }]); onSaved(); } catch (e) { setError(e.message); }
  };
  return html`<${PriceInputs} price=${price} setPrice=${setPrice} />
    <button data-testid="save-price" disabled=${!complete(price)} onClick=${save}>Save price</button>
    ${error && html`<p class="error" role="alert">${error}</p>`}`;
}

export function ModelForm({ cat, item, start, onSaved, onCancel }) {
  const blank = { id: start?.name || "", provider_id: start?.provider_id || "anthropic", label: "", image_input: false, strict_output: false,
    effort_levels: [], max_output_tokens: 32000, fallback_model_id: null, accepted_names: [], enabled: true };
  const [m, setM] = useState(item || blank);
  const [names, setNames] = useState((item?.accepted_names || []).join(", "));
  const [found, setFound] = useState(null); // the answer of the look-up; needed before a new model can be saved
  const [price, setPrice] = useState(NO_PRICE);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (patch) => setM((old) => ({ ...old, ...patch }));
  const provider = cat.providers.find((p) => p.id === m.provider_id);
  const others = cat.models.filter((x) => x.provider_id === m.provider_id && x.id !== m.id && x.price);

  async function lookUp() {
    setBusy(true); setError(""); setFound(null);
    try {
      const out = await get(`/api/ai/models/lookup?provider=${encodeURIComponent(m.provider_id)}&name=${encodeURIComponent(m.id.trim())}`);
      setFound(out); setM(out.model);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  useEffect(() => { if (start) lookUp(); }, []);

  async function save(e) {
    e.preventDefault(); setBusy(true); setError("");
    const body = { ...m, max_output_tokens: Number(m.max_output_tokens), accepted_names: names.split(",").map((n) => n.trim()).filter(Boolean) };
    try {
      if (item) await put(`/api/ai/models/${m.id.split("/").map(encodeURIComponent).join("/")}`, body);
      else await post("/api/ai/models", { ...body, price: found.price || typed(price) });
      onSaved();
    } catch (err) { setError(err.message); setBusy(false); }
  }
  const usable = item || (found && !found.blocked);
  const renamed = (patch) => { set(patch); setFound(null); }; // another model: the filled-in values no longer apply
  const check = (key, text) => html`<label class="inline"><input type="checkbox" data-testid=${`model-${key}`} checked=${m[key]} onChange=${(e) => set({ [key]: e.target.checked })} /> ${text}</label>`;
  return html`<section class="panel" data-testid="model-form"><h3>${item ? `Edit ${item.label}` : "Add a model"}</h3><form onSubmit=${save}>
    ${!item && html`<label>Provider<select data-testid="model-provider" value=${m.provider_id} onChange=${(e) => renamed({ provider_id: e.target.value, fallback_model_id: null })}>
        ${cat.providers.filter((p) => p.enabled).map((p) => html`<option value=${p.id} selected=${p.id === m.provider_id}>${p.label}</option>`)}</select></label>
      <label>Model name, exactly as the provider writes it<input type="text" data-testid="model-id" value=${m.id} onInput=${(e) => renamed({ id: e.target.value })} /></label>
      <p><button type="button" class="secondary" data-testid="look-up" disabled=${busy || !m.id.trim()} onClick=${lookUp}>${busy ? "Looking it up…" : "Look it up"}</button></p>`}
    ${found?.blocked && html`<p class="error" role="alert" data-testid="blocked">${found.blocked}</p>`}
    ${usable && html`
      <label>Name shown in the tool<input type="text" value=${m.label} onInput=${(e) => set({ label: e.target.value })} /></label>
      <fieldset><legend>What the model can do</legend>${!item && html`<p class="hint">Filled in from the price lists, which can be wrong. Correct anything the provider's page says differently.</p>`}
        ${check("image_input", "Reads images")} ${check("strict_output", "Follows a set answer structure (if unsure, leave this off)")}
        <div><strong>Effort levels</strong> ${EFFORTS.map((l) => html`<label class="inline"><input type="checkbox" checked=${m.effort_levels.includes(l)}
          onChange=${(e) => set({ effort_levels: e.target.checked ? [...m.effort_levels, l] : m.effort_levels.filter((x) => x !== l) })} /> ${l}</label>`)}</div>
        <label>Longest answer, in tokens<input type="number" min="1" data-testid="model-max-output" value=${m.max_output_tokens} onInput=${(e) => set({ max_output_tokens: e.target.value })} /></label></fieldset>
      ${provider.api_format === "anthropic" && html`<label>If this model refuses, use<select data-testid="model-fallback" value=${m.fallback_model_id || ""} onChange=${(e) => set({ fallback_model_id: e.target.value || null })}>
        <option value="">No other model</option>${others.map((o) => html`<option value=${o.id} selected=${o.id === m.fallback_model_id}>${o.label}</option>`)}</select></label>`}
      <label>Accepted names <small class="hint">other names the provider may report for this model, separated by commas</small>
        <input type="text" data-testid="model-accepted" value=${names} onInput=${(e) => setNames(e.target.value)} /></label>
      ${!item && (found.price ? html`<div data-testid="listed-price"><strong>Price, USD per million tokens</strong>
          <table><tr>${PRICE_FIELDS.map(([, l]) => html`<th class="num">${l}</th>`)}</tr><tr>${PRICE_FIELDS.map(([k]) => html`<td class="num">${usd(found.price.prices[k])}</td>`)}</tr></table>
          ${found.price.peak_rate && html`<p class="hint">This provider charges less at some hours. This is the higher price.</p>`}
          ${found.disagreement && html`<p class="warn">⚠ The second price list disagrees. ${found.disagreement.reason || "Check the provider's page before adding this model."}</p>`}
          ${found.price.source_url && html`<p class="hint"><a href=${found.price.source_url} target="_blank" rel="noopener">See the provider's price page</a></p>`}</div>`
        : html`<p class="hint">${found.reachable ? "The price list does not include this model, so type its price." : "The price list could not be reached, so type the price."}</p>
          <${PriceInputs} price=${price} setPrice=${setPrice} />`)}`}
    ${error && html`<p class="error" role="alert">${error}</p>`}
    <p class="actions"><button type="button" class="secondary" onClick=${onCancel}>Cancel</button>
      <button data-testid="save-model" disabled=${busy || !usable || (!item && !found.price && !complete(price))}>${item ? "Save" : "Add model"}</button></p>
  </form></section>`;
}

export function ProviderForm({ item, onSaved, onCancel }) {
  const [p, setP] = useState(item || { id: "", label: "", api_format: "openai", base_url: "", api_key_env: "", enabled: true });
  const [error, setError] = useState("");
  const text = (key, label, hint) => html`<label>${label} ${hint && html`<small class="hint">${hint}</small>`}
    <input type="text" data-testid=${`provider-${key}`} value=${p[key] || ""} onInput=${(e) => setP({ ...p, [key]: e.target.value })} /></label>`;
  async function save(e) {
    e.preventDefault(); setError("");
    try { if (item) await put(`/api/ai/providers/${item.id}`, p); else await post("/api/ai/providers", p); onSaved(); } catch (err) { setError(err.message); }
  }
  return html`<section class="panel" data-testid="provider-form"><h3>${item ? `Edit ${item.label}` : "Add a provider"}</h3><form onSubmit=${save}>
    ${!item && text("id", "Name in the price list", "as LiteLLM writes it, for example moonshot. If the second list uses another name, prices are not compared and new models are not suggested.")}
    ${text("label", "Name shown in the tool")}
    <label>Works like<select data-testid="provider-api_format" value=${p.api_format} onChange=${(e) => setP({ ...p, api_format: e.target.value })}>
      <option value="openai" selected=${p.api_format === "openai"}>OpenAI</option><option value="anthropic" selected=${p.api_format === "anthropic"}>Claude</option></select></label>
    ${text("base_url", "Address", item?.id === "anthropic" ? "leave empty for the standard address" : "starts with https://")}
    ${text("api_key_env", "Name of the key in the .env file", "for example MOONSHOT_API_KEY. Never type the key itself here.")}
    ${error && html`<p class="error" role="alert">${error}</p>`}
    <p class="actions"><button type="button" class="secondary" onClick=${onCancel}>Cancel</button><button data-testid="save-provider">${item ? "Save" : "Add provider"}</button></p>
  </form></section>`;
}
