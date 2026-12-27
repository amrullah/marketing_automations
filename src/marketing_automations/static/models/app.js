// Models and prices (ADR 0011): check prices, approve them, and add or edit models and providers.
import { html, render, useState, useEffect } from "../vendor/htm-preact-standalone.module.js";
import { get, post, put } from "../builder/api.js";
import { ModelForm, PriceForm, ProviderForm } from "./forms.js";
import { PRICE_FIELDS, day, usd } from "./shared.js";

const SOURCES = { seed: "Original price file", litellm: "Price list", manual: "Typed by hand" };
const STALE_DAYS = 30;

function Source({ price }) {
  const name = SOURCES[price.source];
  return html`${price.source_url ? html`<a href=${price.source_url} target="_blank" rel="noopener">${name}</a>` : name}, ${day(price.approved_at)}`;
}

function LastChecked({ at }) {
  const stale = !at || Date.now() - new Date(at) > STALE_DAYS * 864e5;
  return html`<p class=${stale ? "hint warn" : "hint"} data-testid="last-checked">${at ? `Prices last checked: ${day(at)}.` : "Prices have never been checked."}
    ${stale && at ? ` That is more than ${STALE_DAYS} days ago.` : ""}</p>`;
}

function Disagreement({ gap }) {
  const names = Object.fromEntries(PRICE_FIELDS);
  return html`<div class="warn" data-testid="disagreement">⚠ The second price list (models.dev) disagrees: ${gap.fields.map((f) =>
    `${names[f.field].toLowerCase()} ${usd(f.modelsdev)} instead of ${usd(f.litellm)}`).join(", ")}. ${gap.reason || "Check the provider's page before approving."}</div>`;
}

function Change({ c, busy, approve }) {
  return html`<div class="card" data-testid="price-change" data-model=${c.model_id}>
    <div class="row-head"><strong>${c.label}</strong><button disabled=${busy} onClick=${() => approve([c])}>Approve</button></div>
    <table><tr><th></th>${PRICE_FIELDS.map(([, l]) => html`<th class="num">${l}</th>`)}</tr>
      <tr><td>Now</td>${PRICE_FIELDS.map(([k]) => html`<td class="num">${c.old ? usd(c.old[k]) : "none"}</td>`)}</tr>
      <tr><td>New</td>${PRICE_FIELDS.map(([k]) => html`<td class="num">${c.old && c.old[k] === c.new[k] ? usd(c.new[k]) : html`<strong>${usd(c.new[k])}</strong>`}</td>`)}</tr></table>
    ${c.peak_rate && html`<p class="hint">This provider charges less at some hours. This is the higher price, so costs are shown as “up to”.</p>`}
    ${c.disagreement && html`<${Disagreement} gap=${c.disagreement} />`}
    <p class="hint">${c.source_url ? html`<a href=${c.source_url} target="_blank" rel="noopener">See the provider's price page</a>` : "The price list gives no link for this model."}</p></div>`;
}

function CheckResult({ result, busy, approve }) {
  const { changes, not_found, compared, unchanged_disagreements: gaps } = result;
  return html`<section class="panel" data-testid="check-result">
    <div class="row-head"><h3>${changes.length ? "Changed prices" : "Check finished"}</h3>
      ${changes.length > 0 && html`<button data-testid="approve-all" disabled=${busy} onClick=${() => approve(changes)}>Approve all shown</button>`}</div>
    ${result.total === 0 && !not_found.length && html`<p data-testid="no-changes">No prices changed. There is nothing to do.</p>`}
    ${changes.length > 0 && html`<p class="hint">USD per million tokens. Nothing is saved until you approve it. A change you leave stays at the old price.</p>`}
    ${!compared && html`<p class="warn" data-testid="not-compared">The second price list (models.dev) could not be reached, so prices were not compared and new models were not looked for.</p>`}
    ${changes.map((c) => html`<${Change} key=${c.model_id} c=${c} busy=${busy} approve=${approve} />`)}
    ${gaps.map((g) => html`<div><strong>${g.label}</strong>: price unchanged. <${Disagreement} gap=${g.disagreement} /></div>`)}
    ${not_found.length > 0 && html`<p class="warn" data-testid="not-found">Not found in the price list, so the price stays as it is: ${not_found.map((m) => m.label).join(", ")}. You can type a new price in the table below.</p>`}
  </section>`;
}

function History({ model }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { get(`/api/ai/prices?model_id=${encodeURIComponent(model.id)}`).then((r) => setRows(r.slice(1))); }, [model.price?.approved_at]);
  if (!rows) return null;
  return html`<tr data-testid="price-history"><td colspan="8">${rows.length === 0 ? html`<span class="hint">No earlier prices.</span>`
    : html`<table><tr><th>Earlier prices</th>${PRICE_FIELDS.map(([, l]) => html`<th class="num">${l}</th>`)}</tr>
      ${rows.map((p) => html`<tr><td><${Source} price=${p} /></td>${PRICE_FIELDS.map(([k]) => html`<td class="num">${p.peak_rate ? "up to " : ""}${usd(p.prices[k])}</td>`)}</tr>`)}</table>`}</td></tr>`;
}

function ModelRow({ m, provider, canType, act, edit, saved }) {
  const [open, setOpen] = useState("");
  const toggle = (what) => setOpen(open === what ? "" : what);
  const off = !m.enabled || !provider.enabled;
  return html`<tr class=${off ? "dim" : ""} data-testid="model-row" data-model=${m.id}>
      <td><strong>${m.label}</strong> <small class="hint">${m.id}</small> ${off && html`<span class="pill gray">${m.enabled ? "Provider switched off" : "Switched off"}</span>`}
        ${m.used_by.length > 0 && html`<div class="note">Used by: ${m.used_by.join(", ")}</div>`}</td>
      ${PRICE_FIELDS.map(([k]) => html`<td class="num">${m.price ? `${m.price.peak_rate ? "up to " : ""}${usd(m.price.prices[k])}` : "–"}</td>`)}
      <td>${m.price ? html`<${Source} price=${m.price} />` : html`<span class="warn">No price: cannot be used</span>`}</td>
      <td><div class="actions"><button class="link" onClick=${() => toggle("history")}>Earlier prices</button>
        ${canType && html`<button class="link" data-testid="type-price" onClick=${() => toggle("price")}>Type a price</button>`}
        <button class="link" onClick=${edit}>Edit</button>
        <button class="link" onClick=${() => act(() => put(`/api/ai/models/${m.id.split("/").map(encodeURIComponent).join("/")}`, { ...m, enabled: !m.enabled }))}>Switch ${m.enabled ? "off" : "on"}</button></div></td></tr>
    ${open === "history" && html`<${History} model=${m} />`}
    ${open === "price" && html`<tr><td colspan="8"><${PriceForm} model=${m} onSaved=${() => { setOpen(""); saved(); }} /></td></tr>`}`;
}

function App() {
  const [cat, setCat] = useState(null);
  const [result, setResult] = useState(null);
  const [listDown, setListDown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState(null); // {kind: "model" | "provider", item?, start?}
  const load = () => get("/api/ai/catalogue").then(setCat);
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  async function act(fn) {
    setBusy(true); setError("");
    try { await fn(); await load(); return true; } catch (e) { setError(e.message); return false; } finally { setBusy(false); }
  }
  const check = async () => {
    setListDown(false);
    const ok = await act(async () => { const r = await post("/api/ai/prices/check"); setResult({ ...r, total: r.changes.length }); });
    if (!ok) { setResult(null); setListDown(true); }
  };
  const approve = (changes) => act(async () => {
    await post("/api/ai/prices", changes.map((c) => ({ model_id: c.model_id, prices: c.new, peak_rate: c.peak_rate, source: c.source, source_url: c.source_url })));
    const done = new Set(changes.map((c) => c.model_id));
    setResult((r) => ({ ...r, changes: r.changes.filter((c) => !done.has(c.model_id)) }));
  });
  const saved = () => { setForm(null); act(async () => {}); };
  if (!cat) return html`<main class="wide"><p>${error || "Loading…"}</p></main>`;
  const provider = (id) => cat.providers.find((p) => p.id === id);
  // A price is typed by hand only when the list cannot give one.
  const canType = (m) => listDown || !!result?.not_found.some((n) => n.model_id === m.id);
  return html`<main class="wide">
    <p><a href="/settings">← Back to Settings</a></p>
    <div class="row-head"><h1>Models and prices</h1><button data-testid="check-prices" disabled=${busy} onClick=${check}>${busy ? "Working…" : "Check prices"}</button></div>
    <${LastChecked} at=${cat.last_checked_at} />
    ${error && html`<p class="error" role="alert">${error}</p>`}
    ${listDown && html`<p class="hint">If you know a new price, you can type it in the table below.</p>`}
    ${result && html`<${CheckResult} result=${result} busy=${busy} approve=${approve} />`}

    ${cat.suggestions.length > 0 && html`<section class="panel"><h3>Newly released models</h3>
      ${cat.suggestions.map((s) => html`<div class="row-head" data-testid="suggestion" key=${`${s.provider_id}/${s.name}`}><span><strong>${s.name}</strong> <span class="hint">${provider(s.provider_id).label}</span></span>
        <span class="actions"><button onClick=${() => setForm({ kind: "model", start: s })}>Add</button>
          <button class="secondary" onClick=${() => act(() => post("/api/ai/suggestions/dismiss", s))}>Dismiss</button></span></div>`)}</section>`}

    ${form?.kind === "model" && html`<${ModelForm} key=${form.item?.id || form.start?.name || "new"} cat=${cat} item=${form.item} start=${form.start} onSaved=${saved} onCancel=${() => setForm(null)} />`}
    ${form?.kind === "provider" && html`<${ProviderForm} key=${form.item?.id || "new"} item=${form.item} onSaved=${saved} onCancel=${() => setForm(null)} />`}

    <section class="panel"><div class="row-head"><h2>Models</h2><button class="secondary" data-testid="add-model" onClick=${() => setForm({ kind: "model" })}>Add a model</button></div>
      <p class="hint">USD per million tokens. Every AI cost in the tool is calculated from these prices.</p>
      ${cat.providers.map((p) => { const mine = cat.models.filter((m) => m.provider_id === p.id); return mine.length > 0 && html`<h3>${p.label}</h3>
        <table><tr><th>Model</th>${PRICE_FIELDS.map(([, l]) => html`<th class="num">${l}</th>`)}<th>Source</th><th></th></tr>
          ${mine.map((m) => html`<${ModelRow} key=${m.id} m=${m} provider=${p} canType=${canType(m)} act=${act} saved=${saved} edit=${() => setForm({ kind: "model", item: m })} />`)}</table>`; })}</section>

    <section class="panel"><div class="row-head"><h2>Providers</h2><button class="secondary" data-testid="add-provider" onClick=${() => setForm({ kind: "provider" })}>Add a provider</button></div>
      <table><tr><th>Provider</th><th>Connection</th><th>Key</th><th></th></tr>
        ${cat.providers.map((p) => html`<tr class=${p.enabled ? "" : "dim"} data-testid="provider-row" data-provider=${p.id}>
          <td><strong>${p.label}</strong> <small class="hint">${p.id}</small> ${!p.enabled && html`<span class="pill gray">Switched off</span>`}</td>
          <td>${p.api_format === "anthropic" ? "Claude-style" : "OpenAI-style"}</td>
          <td>${p.key_set ? html`<span class="pill green">Key is set</span>` : html`<span class="warn">No key. Add <code>${p.api_key_env}=…</code> to the .env file and restart the tool.</span>`}</td>
          <td><div class="actions"><button class="link" onClick=${() => setForm({ kind: "provider", item: p })}>Edit</button>
            <button class="link" onClick=${() => act(() => put(`/api/ai/providers/${p.id}`, { ...p, enabled: !p.enabled }))}>Switch ${p.enabled ? "off" : "on"}</button></div></td></tr>`)}</table></section>
  </main>`;
}
render(html`<${App} />`, document.getElementById("app"));
