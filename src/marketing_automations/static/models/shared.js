export const PRICE_FIELDS = [["input", "Input"], ["output", "Output"], ["cache_write_5m", "Cache write (5 min)"],
  ["cache_write_1h", "Cache write (1 hour)"], ["cache_read", "Cache read"]];
export const usd = (v) => `$${Number(v)}`;
// The original price file has dates without a time: read those as local days, or they can show as the day before.
export const day = (iso) => new Date(iso.length === 10 ? `${iso}T00:00` : iso).toLocaleDateString();
