import type { Category } from "../api/types";

export function formatHours(h: number | null, done = false): string {
  if (done) return "Done";
  if (h === null || h === undefined || !Number.isFinite(h)) return "—";
  if (h > 48) {
    let days = Math.floor(h / 24);
    let hours = Math.round(h - days * 24);
    if (hours === 24) {
      days += 1;
      hours = 0;
    }
    return `${days}d ${hours}h`;
  }
  const total = Math.round(h * 3600);
  const hh = Math.floor(total / 3600);
  const mm = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  return `${hh}:${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
}

/** `pct_complete` from the API is a fraction in 0..1; display it as a percentage. */
export function formatPct(fraction: number): string {
  return `${(fraction * 100).toFixed(1)}%`;
}

/** Per-item chance for the drawer: 1/K for random categories, K (kills/completions) for exact ones. */
export function formatChance(category: Category, k: number): string {
  const exact = category === "exact" || category === "exact_independent";
  return exact ? `${k} kc` : `1/${k}`;
}
