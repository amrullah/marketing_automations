const MAX_VARIATIONS = 3;
const $ = (id) => document.getElementById(id);
const variationsEl = $("variations");

function addVariation(values = {}) {
  if (variationsEl.children.length >= MAX_VARIATIONS) return;
  const row = document.createElement("div");
  row.className = "variation";
  row.innerHTML = `
    <div><label>Headline</label><input type="text" name="headline" maxlength="80" required></div>
    <div><label>Sub-headline / offer</label><input type="text" name="offer" maxlength="60"></div>
    <div><label>CTA</label><input type="text" name="cta" maxlength="24" required></div>
    <button type="button" class="remove" title="Remove" aria-label="Remove variation">✕</button>`;
  row.querySelector('[name=headline]').value = values.headline ?? "";
  row.querySelector('[name=offer]').value = values.offer ?? "";
  row.querySelector('[name=cta]').value = values.cta ?? "Shop Now";
  row.querySelector(".remove").onclick = () => { row.remove(); syncControls(); };
  variationsEl.appendChild(row);
  syncControls();
}

function syncControls() {
  const n = variationsEl.children.length;
  $("add").disabled = n >= MAX_VARIATIONS;
  variationsEl.querySelectorAll(".remove").forEach((b) => (b.hidden = n <= 1));
}

function collectVariations() {
  return [...variationsEl.children].map((row) => ({
    headline: row.querySelector("[name=headline]").value,
    offer: row.querySelector("[name=offer]").value,
    cta: row.querySelector("[name=cta]").value,
  }));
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
      img.alt = v.headline;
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
      li.append(btn, ` — ${run.status}, ${run.variations.length} variation(s)`);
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

$("form").onsubmit = async (e) => {
  e.preventDefault();
  showError("");
  const file = $("image").files[0];
  if (!file) return showError("Choose a product image.");

  const body = new FormData();
  body.append("client", "wineskin");
  body.append("product_image", file);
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

addVariation({ headline: "Style That Speaks", offer: "Starting at ₹899 · Code WELCOME10" });
addVariation({ headline: "The Gift He'll Actually Use", offer: "Premium leather wallets from ₹899" });
loadHistory();
