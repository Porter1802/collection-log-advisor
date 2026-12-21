/** Plain-language numbers for the pages. */

/** "<1 min", "12 min", "1 h 20 min", "14 h", "3 days". */
export function friendlyHours(h: number | null): string {
  if (h === null || !Number.isFinite(h)) return "no known rate";
  const min = Math.round(h * 60);
  if (min < 1) return "<1 min";
  if (min < 60) return `${min} min`;
  if (h < 10) {
    const m = min % 60;
    return m === 0 ? `${min / 60} h` : `${Math.floor(min / 60)} h ${m} min`;
  }
  if (h < 48) return `${Math.round(h)} h`;
  return `${Math.round(h / 24)} days`;
}

/** 0..1 as a whole percentage that never rounds up to certainty or down to nothing. */
export function chancePct(p: number): string {
  if (p >= 1) return "100%";
  if (p > 0.99) return "99%";
  if (p > 0 && p < 0.01) return "<1%";
  return `${Math.round(p * 100)}%`;
}

/** 1234567 -> "1.2m". */
export function gp(n: number): string {
  const short = (v: number, unit: string) => `${v < 10 ? v.toFixed(1).replace(".0", "") : Math.round(v)}${unit}`;
  if (n >= 999_500_000) return short(n / 1e9, "b");
  if (n >= 999_500) return short(n / 1e6, "m");
  if (n >= 1000) return short(n / 1e3, "k");
  return String(n);
}

export type Band = "unknown" | "mythic" | "rare" | "uncommon" | "common" | "everyone";

/** Same cut-offs as the colours on the wiki's collection log table. */
export function rarityBand(pct: number | null): Band {
  if (pct === null) return "unknown";
  if (pct < 0.1) return "mythic";
  if (pct < 10) return "rare";
  if (pct < 25) return "uncommon";
  if (pct < 50) return "common";
  return "everyone";
}

export function rarityText(pct: number | null): string {
  if (pct === null) return "unknown";
  if (pct < 0.1) return "<0.1%";
  return `${pct < 10 ? pct.toFixed(1).replace(".0", "") : Math.round(pct)}%`;
}
