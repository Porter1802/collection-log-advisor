import { describe, expect, it } from "vitest";
import { sortRows } from "./sortActivities";

interface R {
  n: string;
  t: number | null;
  done: boolean;
}
const rows: R[] = [
  { n: "a", t: 5, done: false },
  { n: "b", t: null, done: false },
  { n: "c", t: 1, done: false },
  { n: "d", t: 0, done: true },
  { n: "e", t: 3, done: false },
];
const names = (r: R[]) => r.map((x) => x.n).join("");

describe("sortRows", () => {
  it("asc: done and null last", () => {
    expect(names(sortRows(rows, (r) => r.t, false, true))).toBe("cea" + "bd");
  });
  it("desc: done and null still last", () => {
    expect(names(sortRows(rows, (r) => r.t, true, true))).toBe("aec" + "bd");
  });
  it("without doneLast, only nulls are last", () => {
    expect(names(sortRows(rows, (r) => r.t, false))).toBe("dceab");
  });
  it("sorts strings and does not mutate", () => {
    const copy = [...rows];
    expect(names(sortRows(rows, (r) => r.n, true))).toBe("edcba");
    expect(rows).toEqual(copy);
  });
});
