const MAX_VARIATIONS = 3;
const $ = (id) => document.getElementById(id);
const variationsEl = $("variations");

let templates = [];
const currentTemplate = () => templates.find((t) => t.id === $("template").value);
const textFields = () => (currentTemplate()?.fields ?? []).filter((f) => f.kind !== "image");

function fieldInput(f) {
  const wrap = document.createElement("div");
  const label = document.createElement("label");
  label.textContent = f.label + (f.required ? "" : " (optional)");
  const input = document.createElement("input");
  input.name = f.key;
  if (f.kind === "rating") {
    input.type = "number"; input.min = 1; input.max = 5; input.value = 5;
  } else {
    input.type = "text"; input.maxLength = f.max_chars;
  }
  input.required = f.required;
  wrap.append(label, input);
  return wrap;
}

function addVariation(values = {}) {
  if (variationsEl.children.length >= MAX_VARIATIONS) return;
  const row = document.createElement("div");
  row.className = "variation";
  for (const f of textFields()) {
    const wrap = fieldInput(f);
    const input = wrap.querySelector("input");
    if (values[f.key] !== undefined) input.value = values[f.key];
    row.appendChild(wrap);
  }
  const rm = document.createElement("button");
  rm.type = "button"; rm.className = "remove"; rm.title = "Remove"; rm.textContent = "✕";
  rm.setAttribute("aria-label", "Remove variation");
  rm.onclick = () => { row.remove(); syncControls(); };
  row.appendChild(rm);
  variationsEl.appendChild(row);
  syncControls();
}

function resetVariations() {
  variationsEl.replaceChildren();
  addVariation();
  const t = currentTemplate();
  const hasImage = (t?.fields ?? []).some((f) => f.kind === "image");
  $("image-section").hidden = !hasImage;
  $("image-hint").textContent = t ? `(this template expects a ${t.product_image_mode === "cutout" ? "cut-out with transparent background" : "photo"})` : "";
}

function syncControls() {
  const n = variationsEl.children.length;
  $("add").disabled = n >= MAX_VARIATIONS;
  variationsEl.querySelectorAll(".remove").forEach((b) => (b.hidden = n <= 1));
}

function collectVariations() {
  return [...variationsEl.children].map((row) => {
    const v = {};
    row.querySelectorAll("input").forEach((i) => { v[i.name] = i.value; });
    return v;
  });
}

function showError(message) {
  $("error").hidden = !message;
  $("error").textContent = message || "";
}

function describeError(body) {
  const d = body && body.detail;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).join(".")}: ${e.msg}`).join("\n");
  return typeof d === "string" ? d : "Something went wrong.";
}

function renderRun(run) {
  const grid = $("grid");
  grid.replaceChildren();
  for (const v of run.variations) {
    const card = document.createElement("div");
    card.className = `card ${v.status}`;

    if (v.image_url) {
      const img = document.createElement("img");
      img.src = v.image_url;
      img.alt = Object.values(v.values)[0] || "Generated creative";
      card.appendChild(img);
    } else {
      const ph = document.createElement("div");
      ph.className = "placeholder";
      ph.textContent = "No image";
      card.appendChild(ph);
    }

    const badge = document.createElement("span");
    badge.className = `badge ${v.status}`;
    badge.textContent = v.status === "passed" ? "Passed checks" : "Failed checks";
    card.appendChild(badge);

    if (v.issues.length) {
      const ul = document.createElement("ul");
      for (const issue of v.issues) {
        const li = document.createElement("li");
        li.textContent = issue;
        ul.appendChild(li);
      }
      card.appendChild(ul);
    }

    if (v.image_url) {
      const a = document.createElement("a");
      a.href = v.image_url;
      a.download = `${run.id}-variation-${v.index}.png`;
      a.textContent = "Download PNG";
      card.appendChild(a);
    }
    grid.appendChild(card);
  }
  $("results").hidden = false;
}

async function loadHistory() {
  try {
    const res = await fetch("/api/runs");
    const runs = await res.json();
    const list = $("history");
    list.replaceChildren();
    for (const run of runs) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = run.id;
      btn.onclick = () => { renderRun(run); window.scrollTo({ top: 0, behavior: "smooth" }); };
      li.append(btn, ` — ${run.template_id}, ${run.status}, ${run.variations.length} variation(s)`);
      list.appendChild(li);
    }
    $("history-section").hidden = runs.length === 0;
  } catch { /* history is a convenience; ignore failures */ }
}

$("image").onchange = (e) => {
  const file = e.target.files[0];
  const preview = $("preview");
  preview.hidden = !file;
  if (file) preview.src = URL.createObjectURL(file);
};
$("add").onclick = () => addVariation();
$("template").onchange = resetVariations;

async function init() {
  const [tpls, brands] = await Promise.all([
    fetch("/api/templates").then((r) => r.json()),
    fetch("/api/brands").then((r) => r.json()),
  ]);
  templates = tpls;
  const fill = (el, items) => items.forEach((i) => el.add(new Option(i.name, i.id)));
  fill($("template"), tpls);
  fill($("brand"), brands);
  resetVariations();
  loadHistory();
}

$("form").onsubmit = async (e) => {
  e.preventDefault();
  showError("");
  const file = $("image").files[0];
  if (!$("image-section").hidden && !file) return showError("Choose a product image.");

  const body = new FormData();
  body.append("brand", $("brand").value);
  body.append("template_id", $("template").value);
  if (file && !$("image-section").hidden) body.append("product_image", file);
  body.append("variations", JSON.stringify(collectVariations()));

  const submit = $("submit");
  submit.disabled = true;
  submit.textContent = "Generating…";
  try {
    const res = await fetch("/api/runs", { method: "POST", body });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(describeError(data));
    renderRun(data);
    loadHistory();
  } catch (err) {
    showError(err.message);
  } finally {
    submit.disabled = false;
    submit.textContent = "Generate";
  }
};

init();
