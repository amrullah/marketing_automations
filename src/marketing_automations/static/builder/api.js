// Thin fetch helpers. Errors become plain-language messages the UI can show as-is.
export class ApiError extends Error {
  constructor(message, detail) { super(message); this.detail = detail; }
}

function describe(body, status) {
  const d = body && body.detail;
  if (typeof d === "string") return d;
  if (d && typeof d.message === "string") return d.message;
  if (Array.isArray(d)) return d.map((e) => (typeof e === "string" ? e : e.msg)).join("\n");
  return `Something went wrong (${status}).`;
}

export async function request(method, url, body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const res = await fetch(url, opts);
  const type = res.headers.get("content-type") || "";
  const data = type.includes("json") ? await res.json().catch(() => null) : type.startsWith("image/") ? await res.blob() : await res.text();
  if (!res.ok) throw new ApiError(describe(data, res.status), data && data.detail);
  return data;
}

export const get = (u) => request("GET", u);
export const post = (u, b) => request("POST", u, b ?? {});
export const put = (u, b) => request("PUT", u, b);

export const money = (micro) => `$${(micro / 1e6).toFixed(4)}`;
// A cost with its labels (ADR 0011): `key` is "cost" for cost_micro_usd, "round_cost" for round_cost_micro_usd, ...
export const costText = (o, key = "cost") => `${o[`${key}_up_to`] ? "up to " : ""}${money(o[`${key}_micro_usd`])}${o[`${key}_estimated`] ? " (estimated)" : ""}`;
export const when = (iso) => new Date(iso).toLocaleString();
