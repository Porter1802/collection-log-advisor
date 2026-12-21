import { describe, expect, it } from "vitest";
import type { Drops } from "../api/types";
import { newSince } from "./newSlots";

const drops = (ats: string[], tracked: string | null = "2024-01-01T00:00:00Z"): Drops => ({
  tracked_since: tracked,
  week: 0,
  month: 0,
  year: 0,
  months: [],
  recent: ats.map((at, i) => ({ item_id: i, name: `i${i}`, at, completion_pct: null })),
});

describe("newSince", () => {
  it("celebrates nothing on a first visit or before the first sync", () => {
    expect(newSince(drops(["2026-01-02"]), null)).toEqual({ fresh: [], seen: "2026-01-02" });
    expect(newSince(drops([], null), null)).toEqual({ fresh: [], seen: null });
  });
  it("returns only what is newer, once", () => {
    const d = drops(["2026-01-03", "2026-01-02"]);
    const r = newSince(d, "2026-01-02");
    expect(r.fresh.map((x) => x.at)).toEqual(["2026-01-03"]);
    expect(newSince(d, r.seen).fresh).toEqual([]);
  });
  it("celebrates the first dated drop after a visit with none", () => {
    const first = newSince(drops([]), null);
    expect(newSince(drops(["2026-01-03"]), first.seen).fresh).toHaveLength(1);
  });
});
