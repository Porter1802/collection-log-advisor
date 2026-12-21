/** "just now", "3 min ago", "2 hours ago", "2 days ago". Pure: pass `now`. */
export function relativeTime(iso: string | null, now: number = Date.now()): string {
  if (!iso) return "never";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "unknown time";
  const sec = Math.max(0, Math.floor((now - t) / 1000));
  if (sec < 45) return "just now";
  const plural = (n: number, unit: string) => `${n} ${unit}${n === 1 ? "" : "s"} ago`;
  const min = Math.max(1, Math.floor(sec / 60));
  if (min < 60) return min === 1 ? "1 min ago" : `${min} min ago`;
  const hr = Math.floor(sec / 3600);
  if (hr < 24) return plural(hr, "hour");
  const day = Math.floor(sec / 86400);
  if (day < 60) return plural(day, "day");
  return plural(Math.floor(day / 30), "month");
}
