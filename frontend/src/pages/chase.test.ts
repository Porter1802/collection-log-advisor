import { describe, expect, it } from "vitest";
import type { SlotRow } from "../api/types";
import { chaseRows } from "./Chase";

const slot = (item_id: number, hours: number | null, completion_pct: number | null, extra = {}): SlotRow => ({
  item_id,
  name: `s${item_id}`,
  difficulty: 1,
  completed: false,
  source: null,
  overridden: false,
  activity_count: 1,
  hours,
  activities: ["a"],
  locked: false,
  tabs: [],
  completion_pct,
  price: null,
  goal: false,
  blocked: false,
  obtained_at: null,
  ...extra,
});
const rows = [
  slot(1, 5, 60),
  slot(2, 1, 40),
  slot(3, 2, 0.5),
  slot(4, 1, null),
  slot(5, null, 80),
  slot(6, 1, 90, { completed: true }),
  slot(7, 1, 90, { blocked: true }),
];
const ids = (r: SlotRow[]) => r.map((x) => x.item_id);

describe("chaseRows", () => {
  it("lists catch-up slots quickest first", () => {
    expect(ids(chaseRows(rows, "catchup", 30, 0))).toEqual([2, 1]);
    expect(ids(chaseRows(rows, "catchup", 30, 2))).toEqual([2]);
  });
  it("never treats an unknown percentage as rare", () => {
    expect(ids(chaseRows(rows, "rare", 5, 0))).toEqual([3]);
    expect(ids(chaseRows(rows, "unknown", 0, 0))).toEqual([4]);
  });
});
