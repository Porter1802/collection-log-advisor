import { describe, expect, it } from "vitest";
import { formatHours } from "./format";

describe("formatHours", () => {
  it("formats h:mm:ss", () => {
    expect(formatHours(1.970258196)).toBe("1:58:13");
    expect(formatHours(0.5)).toBe("0:30:00");
  });
  it("uses days above 48h", () => {
    expect(formatHours(50)).toBe("2d 2h");
  });
  it("handles null and done", () => {
    expect(formatHours(null)).toBe("—");
    expect(formatHours(null, true)).toBe("Done");
  });
});
