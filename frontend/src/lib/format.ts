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

/** Needs a set amount (kills, points, laps) instead of a lucky roll. */
export function isFixed(category: Category, k: number): boolean {
  return k === 0 || category === "exact" || category === "exact_independent";
}

/** Per-item odds: "1 in K" for random drops, "K needed" for fixed amounts. */
export function formatChance(category: Category, k: number): string {
  return isFixed(category, k) ? `${k.toLocaleString("en")} needed` : `1 in ${k.toLocaleString("en")}`;
}
