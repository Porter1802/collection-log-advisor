import { describe, expect, it } from "vitest";
import { formatChance, formatHours, formatPct } from "./format";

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

describe("formatPct", () => {
  it("scales the 0-1 API fraction to a percentage", () => {
    expect(formatPct(0.25)).toBe("25.0%");
    expect(formatPct(0)).toBe("0.0%");
    expect(formatPct(1)).toBe("100.0%");
    expect(formatPct(0.12345)).toBe("12.3%");
  });
});

describe("formatChance", () => {
  it("shows 1/K for random and K for exact categories", () => {
    expect(formatChance("neither", 128)).toBe("1 in 128");
    expect(formatChance("independent", 50)).toBe("1 in 50");
    expect(formatChance("exact", 40)).toBe("40 needed");
    expect(formatChance("exact_independent", 12)).toBe("12 needed");
  });
});
