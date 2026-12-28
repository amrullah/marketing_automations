import { html, useState, useEffect, useRef, useMemo } from "../vendor/htm-preact-standalone.module.js";
import { get, post, put, request, costText, when } from "./api.js";
import { Controls } from "./controls.js";
import { Preview } from "./preview.js";
import { DEFAULT_AIDS } from "./layout.js";
import { MakeCopy, BaseNote } from "./copy.js";
import { ChoicePicker } from "./choice.js";
import { MissingNote } from "./missing.js";
import { dropForm } from "./brief.js";

const SOURCE = { ai_create: "AI first draft", ai_edit: "AI edit", ai_suggest: "Accepted suggestion", controls: "Controls", drag: "Moved or resized", import: "Imported", seed: "Starting version", copy: "Made as a brand copy", promote: "Promoted from a copy" };

function Chat({ tid, busy, run, log, setLog, picker, sent, text, setText, input }) {
  const send = async (e) => {
    e.preventDefault();
    const message = text.trim(); if (!message || busy) return;
    setText("");
    const history = log.map((m) => ({ role: m.role, content: m.text }));
    setLog((l) => [...l, { role: "user", text: message }]);
    const out = await run(() => post(`/api/builder/templates/${tid}/chat`, { message, history, ...sent }));
    if (out) setLog((l) => [...l, { role: "assistant", text: out.notes || "Done.", cost: costText(out, "round_cost") }]);
  };
  return html`<div class="panel"><h3>Ask the AI for changes</h3>
    ${picker}
    <div class="chatlog">${log.length === 0 && html`<p class="hint">For anything the controls don't cover, e.g. “add a soft shadow under the product” or “make it feel more premium”.</p>`}
      ${log.map((m) => html`<div class=${`msg ${m.role}`}>${m.text}${m.cost != null && html`<small> · ${m.cost}</small>`}</div>`)}</div>
    <form class="chatform" onSubmit=${send}>
      <input type="text" ref=${input} value=${text} placeholder="Describe a change…" onInput=${(e) => setText(e.target.value)} disabled=${busy} />
      <button disabled=${busy || !text.trim()}>Send</button></form></div>`;
}

function Suggestions({ tid, busy, run, onAccepted, setLog, picker, sent, chatSent }) {
  const [items, setItems] = useState(null);
  const ask = async () => { const out = await run(() => post(`/api/builder/templates/${tid}/suggest`, sent)); if (out) setItems(out.suggestions); };
  const accept = async (s, i) => {
    const out = await run(() => post(`/api/builder/templates/${tid}/accept`, { change_request: s.change_request, ...chatSent }));
    if (out) { setItems((l) => l.filter((_, j) => j !== i)); setLog((l) => [...l, { role: "assistant", text: `Applied “${s.title}”. ${out.notes}`, cost: costText(out, "round_cost") }]); onAccepted(); }
  };
  return html`<div class="panel"><div class="row-head"><h3>Suggest improvements</h3>
      <button class="secondary" disabled=${busy} onClick=${ask}>Ask the AI to critique</button></div>
    ${picker}
    ${items && items.length === 0 && html`<p class="hint">No more suggestions.</p>`}
    ${(items || []).map((s, i) => html`<div class="suggestion"><strong>${s.title}</strong><p>${s.why}</p>
      <button disabled=${busy} onClick=${() => accept(s, i)}>Accept</button>
      <button class="secondary" onClick=${() => setItems((l) => l.filter((_, j) => j !== i))}>Ignore</button></div>`)}</div>`;
}

function Checks({ result }) {
  if (!result) return null;
  return html`<div class="panel"><h3>Text-length stress test ${result.passed ? html`<span class="pill green">Passed</span>` : html`<span class="pill red">Failed</span>`}</h3>
    ${result.fit_issues.length > 0 && html`<ul class="error">${result.fit_issues.map((i) => html`<li>${i}</li>`)}</ul>`}
    ${result.contrast_warnings.length > 0 && html`<p><strong>Contrast warnings</strong> (these don't block saving)</p><ul class="warn">${result.contrast_warnings.map((i) => html`<li>${i}</li>`)}</ul>`}
    ${result.contrast_unknown.length > 0 && html`<details><summary>Not checkable (${result.contrast_unknown.length})</summary><ul>${result.contrast_unknown.map((i) => html`<li>${i}</li>`)}</ul></details>`}
    <div class="shots">${result.shots.map((s) => html`<figure><img src=${s.url} alt=${s.label} loading="lazy" /><figcaption>${s.label}</figcaption></figure>`)}</div></div>`;
}

export function Editor({ tid, meta, back }) {
  const [st, setSt] = useState(null);
  const [draft, setDraft] = useState(null);      // unsaved control values (settings)
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [log, setLog] = useState([]);
  const [message, setMessage] = useState("");    // the chat box, which the missing-field notice can fill
  const chatInput = useRef(null);
  const [checks, setChecks] = useState(null);
  const [name, setName] = useState("");
  const [failedRev, setFailedRev] = useState(null); // revision whose save failed the stress test
  const [lastCost, setLastCost] = useState(null);
  const [aids, setAids] = useState(DEFAULT_AIDS);
  const [copying, setCopying] = useState(false);
  const [picked, setPicked] = useState({});      // model choices changed here and sent with the next request
  useEffect(() => { get("/api/settings/layout-aids").then(setAids).catch(() => {}); }, []);

  const apply = (s) => { setSt(s); setDraft(s.head.settings); setName(s.template.name); };
  const reload = () => get(`/api/builder/templates/${tid}`).then(apply).catch((e) => setError(e.message));
  useEffect(() => { reload(); }, [tid]);

  // An AI action. A failed one may have cost money: its cost is read from the call log (ADR 0012 #6).
  const runAI = async (fn) => {
    const seen = Math.max(0, ...(st?.calls || []).map((c) => c.id));
    const out = await run(fn);
    if (!out) {
      const now = await get(`/api/builder/templates/${tid}`).catch(() => null);
      const call = now?.calls.at(-1);
      if (call && call.id > seen) setLastCost(costText(call));
    }
    return out;
  };

  // Runs a call, shows a spinner and a plain message on failure; returns the result or null.
  const run = async (fn) => {
    setError(""); setBusy(true);
    try { const out = await fn(); if (out && out.round_cost_micro_usd != null) setLastCost(costText(out, "round_cost")); await reload(); return out; }
    catch (e) {
      setError(e.message + (e.detail?.violations ? "\n• " + e.detail.violations.join("\n• ") : ""));
      if (e.detail?.stress) setChecks(e.detail.stress);
      await reload().catch(() => {}); return null;
    } finally { setBusy(false); }
  };

  // Controls commit one revision per commit (slider release / 1 s idle), not one per pixel.
  const idle = useRef(null);
  const commit = async (settings, extra = {}) => {
    clearTimeout(idle.current);
    setError("");
    try { apply(await put(`/api/builder/templates/${tid}/controls`, { settings, ...extra })); setChecks(null); }
    catch (e) { setError(e.message); }
  };
  const onControl = (settings, { now = false, extra } = {}) => {
    setDraft(settings);
    clearTimeout(idle.current);
    if (now) commit(settings, extra); else idle.current = setTimeout(() => commit(settings, extra), 1000);
  };

  // Cmd/Ctrl+Z undoes, with Shift redoes; ignored while typing so text fields keep their own undo (ADR 0004 #2).
  const history = useRef({});
  history.current = { busy, canUndo: !!st?.head.parent_id, canRedo: !!st?.can_redo };
  useEffect(() => {
    const key = (e) => {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z" || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable) return;
      const h = history.current;
      if (h.busy) return;
      e.preventDefault();
      if (e.shiftKey) { if (h.canRedo) run(() => post(`/api/builder/templates/${tid}/redo`)); }
      else if (h.canUndo) run(() => post(`/api/builder/templates/${tid}/undo`));
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  if (!st) return html`<main class="wide"><a href="#/">← All templates</a><p>${error || "Loading…"}</p></main>`;
  const t = st.template, head = st.head;
  const dirty = JSON.stringify(draft) !== JSON.stringify(head.settings);
  const status = t.status === "retired" ? ["Retired", "gray"] : t.status === "draft" ? ["Draft", "amber"]
    : t.has_unpublished_changes ? ["Saved · unsaved changes", "amber"] : ["Saved", "green"];

  const doChecks = async () => setChecks(await run(() => post(`/api/builder/templates/${tid}/checks`)));
  const doSave = async (force = false) => {
    setFailedRev(null);
    const out = await run(() => post(`/api/builder/templates/${tid}/save`, { name, force })
      .catch((e) => { if (e.detail?.stress) setFailedRev(head.id); throw e; }));
    if (out) { setChecks(out.stress); dropForm(tid); }  // no more rounds after a save
  };
  const rename = async () => { const n = prompt("New name", t.name); if (n && n.trim()) await run(() => post(`/api/builder/templates/${tid}/rename`, { name: n })); };
  const duplicate = async () => {
    const fd = new FormData(); fd.append("from_template_id", tid);
    try { const o = await request("POST", "/api/builder/templates", fd); location.hash = `#/t/${o.template.id}`; } catch (e) { setError(e.message); }
  };

  // Fills the chat box only: the owner may edit the message before sending it.
  const suggestMessage = (text) => { setMessage(text); chatInput.current?.focus(); };
  const dismissMissing = () => run(() => post(`/api/builder/templates/${tid}/dismiss-missing-note`));

  const isCopy = t.kind === "copy";
  const picker = (feature, label, testid) => {
    const stored = st.ai_choices[feature];
    return html`<${ChoicePicker} options=${meta.ai_options[feature].models} value=${picked[feature] || stored} label=${label} testid=${testid}
      disabled=${busy} onChange=${(v) => setPicked((p) => ({ ...p, [feature]: v }))} />
      ${!picked[feature] && stored.note && html`<p class="warn" data-testid="choice-note">${stored.note}</p>`}`;
  };
  const promote = async () => {
    const n = prompt("Name for the new shared template", t.name.replace(/ – .*$/, "")); if (!n || !n.trim()) return;
    try { const o = await post(`/api/builder/templates/${tid}/promote`, { name: n }); location.hash = `#/t/${o.template.id}`; } catch (e) { setError(e.message); }
  };
  const dismissNote = () => run(() => post(`/api/builder/templates/${tid}/dismiss-base-note`)).then(reload);

  return html`<main class="editor">
    <header class="edhead">
      <a href="#/" onClick=${back}>← All templates</a>
      <h1>${t.name} <span class=${`pill ${status[1]}`}>${status[0]}</span></h1>
      ${isCopy && html`<p class="hint" data-testid="copy-info">Copy for <strong>${t.brand_name}</strong> of <a href=${`#/t/${t.base_template_id}`}>${t.base_name}</a> <${BaseNote} t=${t} onDismiss=${dismissNote} /></p>`}
      <div class="edactions">
        <button class="secondary" onClick=${rename}>Rename</button>
        ${isCopy ? html`<button class="secondary" onClick=${promote}>Promote to template</button>`
          : html`<button class="secondary" onClick=${duplicate}>Duplicate</button>
            ${t.status === "active" && html`<button class="secondary" data-testid="make-copy" onClick=${() => setCopying(true)}>Make a copy for a brand</button>`}`}
        <a class="btnlink" href=${`/api/builder/templates/${tid}/export`}>Export</a>
      </div>
      <div class="cost" title="Calculated from your approved prices on the Models and prices screen">AI cost for this template: <strong>${costText(t)}</strong>${lastCost != null && html` · <span data-testid="last-cost">last round ${lastCost}</span>`}
        ${st.drafts.length > 0 && html` · <a href=${`#/d/${tid}`} data-testid="other-drafts">Drafts from this brief</a>`}</div>
    </header>
    ${copying && html`<${MakeCopy} base=${t} brands=${meta.brands} onDone=${(id) => { setCopying(false); location.hash = `#/t/${id}`; }} onCancel=${() => setCopying(false)} />`}
    ${error && html`<p class="error" role="alert">${error}</p>`}
    ${busy && html`<p class="busy">Working… AI rounds can take a few minutes.</p>`}
    ${st.missing_note && html`<${MissingNote} meta=${meta} note=${st.missing_note} busy=${busy} onUse=${suggestMessage} onDismiss=${dismissMissing} />`}

    <div class="cols">
      <div class="left">
        <${Chat} tid=${tid} busy=${busy} run=${runAI} log=${log} setLog=${setLog} sent=${picked.template_edit}
          text=${message} setText=${setMessage} input=${chatInput} picker=${picker("template_edit", "Chat changes", "chat")} />
        <${Suggestions} tid=${tid} busy=${busy} run=${runAI} onAccepted=${() => {}} setLog=${setLog} sent=${picked.template_suggest}
          chatSent=${picked.template_edit} picker=${picker("template_suggest", "Suggest improvements", "suggest")} />
        <${Controls} meta=${meta} head=${head} draft=${draft} onChange=${onControl} />
        <div class="panel"><h3>History</h3>
          <button class="secondary" data-testid="undo-button" disabled=${busy || !head.parent_id} onClick=${() => run(() => post(`/api/builder/templates/${tid}/undo`))}>Undo</button>
          <button class="secondary" data-testid="redo-button" disabled=${busy || !st.can_redo} onClick=${() => run(() => post(`/api/builder/templates/${tid}/redo`))}>Redo</button>
          <ol class="history">${st.history.map((r) => html`<li class=${r.id === head.id ? "current" : ""}>
            <button class="link" disabled=${busy} onClick=${() => run(() => post(`/api/builder/templates/${tid}/goto`, { revision_id: r.id }))}>
              ${SOURCE[r.source] || r.source}</button> <small>${when(r.created_at)}${r.id === st.published_revision_id ? " · saved version" : ""}</small>
            ${r.note && html`<div class="note">${r.note}</div>`}</li>`)}</ol></div>
      </div>
      <div class="right">
        <${Preview} tid=${tid} meta=${meta} head=${head} draft=${draft} dirty=${dirty} aids=${aids}
          onLive=${setDraft} onCommit=${(s) => commit(s, { source: "drag" })} onNudge=${(s) => onControl(s, { extra: { source: "drag" } })} />
        <div class="panel savebar"><label>Template name<input type="text" value=${name} onInput=${(e) => setName(e.target.value)} /></label>
          <button class="secondary" disabled=${busy || dirty} onClick=${doChecks}>Run stress test</button>
          <button data-testid="save-button" disabled=${busy || dirty} onClick=${() => doSave()}>${t.status === "draft" ? "Save template" : "Save changes"}</button>
          ${failedRev === head.id && html`<button class="secondary" disabled=${busy || dirty} onClick=${() => doSave(true)}>Save anyway</button>`}
          <p class="hint">Saving runs the stress test (short, long and maximum-length text). If text overflows, you can fix it or save anyway. ${dirty ? "Waiting for your latest control change to be recorded…" : ""}</p></div>
        <${Checks} result=${checks} />
      </div>
    </div>
  </main>`;
}
