// Number and date formatting (from the Funny Oracle formatters). UTC is stored; local time is displayed.
const nf = (d: number) => new Intl.NumberFormat("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const ok = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export const px = (v: unknown) => (ok(v) ? nf(Math.abs(v) >= 1 ? 2 : 4).format(v) : "—");
export const num = (v: unknown, d = 3) => (ok(v) ? nf(d).format(v) : "—");
export const share = (v: unknown, d = 0) => (ok(v) ? `${(v * 100).toFixed(d)}%` : "—");
export const signed = (v: unknown, d = 2) => (ok(v) ? `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(v).toFixed(d)}` : "—");
export const usd = (v: unknown) => (ok(v) ? `$${v.toFixed(4)}` : "—");

export function priceChange(price: unknown, input: unknown): number | null {
  if (!ok(price) || !ok(input) || input <= 0) return null;
  const change = (price / input - 1) * 100;
  return ok(change) ? change : null;
}

export function changeLabel(percent: number | null): string {
  if (percent == null) return "—";
  const magnitude = Math.abs(percent).toFixed(2);
  const sign = magnitude === "0.00" ? "" : percent > 0 ? "+" : "−";
  return `${sign}${magnitude}%`;
}

export function httpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

export function dt(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });
}

/** ▲ / ▼ text for a probability of going up or a score (direction is never colour alone). */
export function dir(v: unknown, mid = 0): string {
  if (!ok(v)) return "";
  return v > mid ? "▲" : v < mid ? "▼" : "•";
}
