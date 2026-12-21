import { html, render, useState, useEffect, useRef } from "../vendor/htm-preact-standalone.module.js";
import { get, post, put, request, money, when } from "../builder/api.js";
import { Frame } from "../common/preview.js";
import { cleanUp, takeFiles, PHOTO_BACKGROUNDS } from "../common/cleanup.js";
import { instantChecks, isChromium } from "./checks.js";
import { MakeCopy, BaseNote } from "../builder/copy.js";

const DEFAULT_LIMITS = { hook_max_words: 7, cta_max_words: 3, total_max_words: 20 };
const SAVE_DELAY = 1000; // typing is saved on blur or after 1 s idle (ADR 0004 #5)
const draftIdFromHash = () => new URLSearchParams(location.hash.slice(1)).get("draft");
const typing = (el) => el && (["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || el.isContentEditable);

function App() {
  const [brands, setBrands] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [limits, setLimits] = useState(DEFAULT_LIMITS);
  const [brandId, setBrandId] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [values, setValues] = useState({});
  const [creative, setCreative] = useState(null);   // the server's view of the draft, once one exists
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");              // "" | "review" | "generate"
  const [run, setRun] = useState(null);
  const [past, setPast] = useState(null);            // a previous run being looked at; the current result stays in `run`
  const [continueList, setContinueList] = useState([]);
  const [showArchived, setShowArchived] = useState(false);
  const [history, setHistory] = useState([]);
  const [copying, setCopying] = useState(false);

  // Latest state for handlers that outlive a render (timers, key presses, async saves).
  const live = useRef({});
  live.current = { brandId, templateId, values, creative };
  const timer = useRef(null);
  const chain = useRef(Promise.resolve());  // saves run one after another, so revisions keep the typed order

  const template = templates.find((t) => t.id === templateId);
  const fields = (template?.fields || []).filter((f) => f.kind !== "image");
  const wantsImage = (template?.fields || []).some((f) => f.kind === "image");
  const closed = creative && creative.status !== "open";
  const checks = instantChecks(values, template?.fields || [], limits);

  const dismissNote = () => post(`/api/builder/templates/${templateId}/dismiss-base-note`).then(() => reloadTemplates()).catch(fail);
  const fail = (e) => setError(e.message || String(e));
  const adopt = (c) => { setCreative(c); location.hash = `draft=${c.id}`; };
  const refreshLists = async () => {
    setContinueList(await get(`/api/creatives?status=${showArchived ? "archived" : "open"}&limit=10`));
    setHistory(await get("/api/runs"));
  };

  useEffect(() => {
    (async () => {
      try {
        const [b, t, l] = await Promise.all([get("/api/brands"), get("/api/templates"), get("/api/settings/instant-checks")]);
        setBrands(b); setTemplates(t); setLimits(l);
        const id = draftIdFromHash();
        if (id) await open(id);
      } catch (e) { fail(e); }
    })();
  }, []);
  // The template list depends on the brand: that brand's copies come first (ADR 0008 #5).
  const reloadTemplates = async (id = brandId) => {
    const t = await get(`/api/templates${id ? `?brand_id=${encodeURIComponent(id)}` : ""}`);
    setTemplates(t);
    if (!live.current.creative && !t.some((x) => x.id === live.current.templateId)) { setTemplateId(""); setValues({}); }
  };
  const mounted = useRef(false);
  useEffect(() => { if (mounted.current) reloadTemplates().catch(fail); mounted.current = true; }, [brandId]);
  useEffect(() => { refreshLists().catch(() => {}); }, [showArchived, creative?.id, creative?.status, creative?.updated_at]);

  const open = async (id) => {
    const c = await get(`/api/creatives/${id}`);
    setBrandId(c.brand); setTemplateId(c.template_id); setValues(c.head.values); setRun(null); setError(""); adopt(c);
  };

  // Save the typed values: the first change creates the draft, later ones add a revision.
  const flush = () => {
    clearTimeout(timer.current);
    chain.current = chain.current.then(async () => {
      const { brandId, templateId, values, creative } = live.current;
      if (!brandId || !templateId || (creative && creative.status !== "open")) return;
      if (creative && JSON.stringify(creative.head.values) === JSON.stringify(values)) return;
      try {
        const c = creative ? await post(`/api/creatives/${creative.id}/revisions`, { values }) : await post("/api/creatives", { brand: brandId, template_id: templateId, values });
        live.current.creative = c; setCreative(c); location.hash = `draft=${c.id}`;
      } catch (e) { fail(e); }
    });
    return chain.current;
  };
  const edit = (next) => { setValues(next); live.current.values = next; clearTimeout(timer.current); timer.current = setTimeout(flush, SAVE_DELAY); };
  // The first change after picking a brand and a template saves the draft straight away.
  const change = (key, v) => { const next = { ...live.current.values, [key]: v }; edit(next); if (!live.current.creative) flush(); };

  const upload = async (e) => {
    const [picked] = takeFiles(e);
    const file = picked && await cleanUp(picked, { removeBackground: true, backgrounds: PHOTO_BACKGROUNDS });
    if (!file) return;
    setError("");
    try {
      await flush();
      if (!live.current.creative) { live.current.values = { ...live.current.values }; await flush(); }
      let c = live.current.creative;
      if (!c) { c = await post("/api/creatives", { brand: brandId, template_id: templateId, values: live.current.values }); }
      const fd = new FormData(); fd.append("product_image", file);
      c = await request("POST", `/api/creatives/${c.id}/product-image`, fd);
      live.current.creative = c; adopt(c);
    } catch (err) { fail(err); }
  };

  const act = async (path, body) => {   // undo, redo, apply and archive change the draft; the page follows the server
    setError("");
    try {
      await flush();
      const c = await post(`/api/creatives/${live.current.creative.id}/${path}`, body);
      setValues(c.head.values); live.current.values = c.head.values; live.current.creative = c; adopt(c);
    } catch (e) { fail(e); }
  };
  const undo = () => creative && act("undo"), redo = () => creative && act("redo");

  useEffect(() => {   // Cmd/Ctrl+Z, and Shift for redo; text fields keep the browser's own undo (ADR 0004 #2)
    const onKey = (e) => {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z" || typing(document.activeElement)) return;
      e.preventDefault();
      (e.shiftKey ? redo : undo)();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [creative?.id]);

  const critique = async () => {
    setBusy("review"); setError("");
    try { await flush(); const r = await post(`/api/creatives/${live.current.creative.id}/review`); await open(live.current.creative.id); }
    catch (e) { fail(e); }
    setBusy("");
  };

  const generate = async () => {
    setBusy("generate"); setError("");
    try {
      await flush();
      if (!live.current.creative) await flush();
      const result = await post(`/api/creatives/${live.current.creative.id}/generate`);
      await open(live.current.creative.id);   // reloads the now-closed draft and clears the result, so set it afterwards
      setRun(result); setPast(null);
    } catch (e) { fail(e); }
    setBusy("");
  };

  const copy = async () => {
    try { const c = await post(`/api/creatives/${creative.id}/copy`); setRun(null); await open(c.id); } catch (e) { fail(e); }
  };
  const newDraft = () => { location.hash = ""; setCreative(null); setValues({}); setRun(null); setError(""); live.current = { brandId, templateId, values: {}, creative: null }; };

  const shown = past || run;
  const resultRef = useRef(null);
  useEffect(() => { if (past) resultRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [past?.id]);
  const head = creative?.head;
  const previewLoad = () => post("/api/creatives/preview", { brand: brandId, template_id: templateId, values, product_image_uri: head?.product_image_uri || null });
  const review = creative?.review;
  const stale = (s) => (head?.values[s.field] || "") !== s.current;
  const freshIds = review ? review.items.flatMap((i) => i.suggestions).filter((s) => !stale(s)).map((s) => s.id) : [];

  return html`<main class="wide">
    <h1>Creative Generator <small>1080×1350</small> <a class="settings-link" href="/settings">Settings</a></h1>
    ${error && html`<p class="error" role="alert" data-testid="error">${error}</p>`}

    <section class="panel continue">
      <div class="row-head"><h3>Continue</h3>
        <label class="inline"><input type="checkbox" checked=${showArchived} onChange=${(e) => setShowArchived(e.target.checked)} /> Show archived</label></div>
      <ul data-testid="continue-list">${continueList.length === 0 && html`<li class="hint">No drafts yet.</li>`}
        ${continueList.map((d) => html`<li>
          <button class="link" data-testid="continue-item" onClick=${() => open(d.id).catch(fail)}>${brands.find((b) => b.id === d.brand)?.name || d.brand} · ${templates.find((t) => t.id === d.template_id)?.name || d.template_id}${d.headline ? ` · “${d.headline}”` : ""}</button>
          <span class="hint"> edited ${when(d.updated_at)}</span>
          ${showArchived ? html`<button class="link" onClick=${() => post(`/api/creatives/${d.id}/unarchive`).then(refreshLists).catch(fail)}>Reopen</button>`
            : html`<button class="link" onClick=${() => post(`/api/creatives/${d.id}/archive`).then(() => { if (creative?.id === d.id) newDraft(); return refreshLists(); }).catch(fail)}>Archive</button>`}</li>`)}</ul>
    </section>

    <div class="cols">
      <div>
        <section class="panel">
          <div class="pickers">
            <label>Brand<select data-testid="brand-select" value=${brandId} disabled=${!!creative} onChange=${(e) => setBrandId(e.target.value)}>
              <option value="">Choose a brand…</option>${brands.map((b) => html`<option value=${b.id}>${b.name}</option>`)}</select></label>
            <label>Template<select data-testid="template-select" value=${templateId} disabled=${!!creative} onChange=${(e) => { setTemplateId(e.target.value); setValues({}); }}>
              <option value="">Choose a template…</option>
              ${templates.some((t) => t.kind === "copy") && html`<optgroup label=${`${templates.find((t) => t.kind === "copy").brand_name} copies`}>
                ${templates.filter((t) => t.kind === "copy").map((t) => html`<option value=${t.id}>Copy · ${t.name}${t.base_retired ? " (base retired)" : t.base_changed ? " (base changed)" : ""}</option>`)}</optgroup>`}
              <optgroup label="Base templates">${templates.filter((t) => t.kind !== "copy").map((t) => html`<option value=${t.id}>${t.name}</option>`)}</optgroup></select></label>
          </div>
          ${template?.kind === "copy" && html`<p class="hint" data-testid="copy-note">Copy for ${template.brand_name} of ${template.base_name}. <${BaseNote} t=${template} onDismiss=${dismissNote} /></p>`}
          ${!creative && brandId && template && template.kind !== "copy" && html`<p><button class="link" data-testid="make-copy" onClick=${() => setCopying(true)}>Make a copy for ${brands.find((b) => b.id === brandId)?.name}</button></p>`}
          ${copying && html`<${MakeCopy} base=${template} brands=${brands} brandId=${brandId} onDone=${(id) => { location.href = `/builder#/t/${id}`; }} onCancel=${() => setCopying(false)} />`}
          ${creative && html`<p class="hint">Brand and template are fixed for this draft. <button class="link" onClick=${newDraft}>Start a new draft</button></p>`}
        </section>

        ${creative && (creative.mismatch.removed.length || creative.mismatch.missing_required.length || creative.mismatch.over_max.length) ? html`
          <section class="panel warn" data-testid="mismatch-banner"><strong>The template changed since this draft started.</strong>
            <ul>${creative.mismatch.removed.map((k) => html`<li>“${k}” is no longer on the template. Your text is kept but not shown.</li>`)}
              ${creative.mismatch.missing_required.map((l) => html`<li>${l} is now required and is empty.</li>`)}
              ${creative.mismatch.over_max.map((o) => html`<li>${o.field} is ${o.length} characters; the maximum is now ${o.max}.</li>`)}</ul></section>` : null}

        ${template && brandId && html`<section class="panel">
          <div class="row-head"><h3>Copy</h3>
            <span class="actions">
              <button class="secondary" data-testid="undo-button" disabled=${!creative?.can_undo} onClick=${undo}>Undo</button>
              <button class="secondary" data-testid="redo-button" disabled=${!creative?.can_redo} onClick=${redo}>Redo</button></span></div>
          ${closed && html`<p class="hint" data-testid="read-only-note">This creative was generated and is a record of what was sent. <button class="link" data-testid="edit-copy" onClick=${copy}>Edit a copy</button></p>`}
          ${checks.total && html`<p class="warn" data-testid="warning-total">${checks.total}</p>`}
          ${fields.map((f) => html`<label>${f.label}${f.required ? "" : " (optional)"}
            <input type="text" data-testid=${`field-${f.key}`} maxlength=${f.max_chars} value=${values[f.key] || ""} disabled=${closed}
              onInput=${(e) => change(f.key, e.target.value)} onBlur=${flush} /></label>
            ${checks.perField[f.key] && html`<p class="warn" data-testid=${`warning-${f.key}`}>${checks.perField[f.key]}</p>`}`)}
          ${wantsImage && html`<label>Product image <span class="hint">(${template.product_image_mode === "cutout" ? "a cut-out with a transparent background" : "a photo"})</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" data-testid="product-image-input" disabled=${closed} onChange=${upload} /></label>
            ${head?.product_image_url && html`<img class="thumb" alt="" src=${head.product_image_url} />`}`}
          <p><button data-testid="generate-button" disabled=${!!busy || closed || !template || !brandId} onClick=${generate}>${busy === "generate" ? "Generating…" : "Generate"}</button></p>
        </section>`}

        ${history.length > 0 && html`<section class="panel" data-testid="previous-runs"><h3>Previous runs</h3><ul class="plain runs">${history.map((r) => html`<li class=${past?.id === r.id ? "selected" : ""}>
          <button class="link" data-testid="past-run" onClick=${() => setPast(r)}>${r.id}</button> — ${r.template_id}, ${r.status}</li>`)}</ul></section>`}
      </div>

      <div class="right">
        ${template && brandId && html`<section class="panel preview">
          <h3>Preview</h3>
          ${!isChromium() && html`<p class="hint" data-testid="browser-note">Preview may differ slightly from the generated image outside Chrome/Edge.</p>`}
          <${Frame} load=${previewLoad} width=${400} testid="preview-frame" title="Preview"
            deps=${[brandId, templateId, JSON.stringify(values), head?.product_image_uri]} />
        </section>`}

        ${creative && !closed && html`<section class="panel critique">
          <div class="row-head"><h3>AI critique</h3>
            <button data-testid="critique-button" disabled=${!!busy} onClick=${critique}>${busy === "review" ? "Reviewing…" : "Ask the AI to critique"}</button></div>
          <p class="hint">An informed opinion, not evidence of performance. Each review costs money.</p>
          ${review && html`<div>
            <p class="cost" data-testid="critique-cost">This review: ${money(review.cost_micro_usd)} · all reviews of this draft: ${money(creative.review_costs_micro_usd)}</p>
            ${review.items.map((i) => html`<div class="verdict" data-testid="verdict">
              <p><span class=${`pill ${i.verdict === "fine" ? "green" : "amber"}`}>${i.verdict === "fine" ? "Fine" : "Needs work"}</span> <strong>${{ hook: "Hook", cta: "Call to action", visual_style: "Visual style", text_amount: "Amount of text", pushiness: "Too pushy?" }[i.key]}</strong></p>
              <p>${i.why}</p>
              ${i.suggestions.map((s) => html`<div class=${stale(s) ? "suggestion dim" : "suggestion"}>
                <div><span class="hint">${fields.find((f) => f.key === s.field)?.label || s.field}:</span> <s>${s.current}</s> → <strong>${s.suggested}</strong></div>
                ${stale(s) ? html`<span class="hint">text changed since review</span>`
                  : html`<button data-testid=${`apply-${s.id}`} onClick=${() => act("apply", { review_id: review.id, suggestion_ids: [s.id] })}>Apply</button>`}</div>`)}</div>`)}
            ${freshIds.length > 1 && html`<button data-testid="apply-all" onClick=${() => act("apply", { review_id: review.id, suggestion_ids: freshIds })}>Apply all suggestions</button>`}
          </div>`}
        </section>`}

        ${shown && html`<section class="panel" data-testid=${past ? "past-result" : "result"} ref=${resultRef}>
          <div class="row-head"><h3>${past ? `Previous run ${past.id}` : "Result"}</h3>
            ${past && html`<button class="link" data-testid="back-to-current" onClick=${() => setPast(null)}>${run ? "Back to current result" : "Close"}</button>`}</div>
          ${past && html`<p class="hint">${past.template_id} · ${past.status}</p>`}
          ${shown.variations.map((v) => html`<div class=${`card ${v.status}`}>
            ${v.image_url ? html`<img src=${v.image_url} alt="Generated creative" />` : html`<div class="placeholder">No image</div>`}
            <span class=${`badge ${v.status}`}>${v.status === "passed" ? "Passed checks" : "Failed checks"}</span>
            <ul>${v.issues.map((x) => html`<li>${x}</li>`)}</ul>
            ${v.image_url && html`<a href=${v.image_url} download=${`${shown.id}.png`}>Download PNG</a>`}</div>`)}</section>`}
      </div>
    </div>

  </main>`;
}

render(html`<${App} />`, document.getElementById("app"));
