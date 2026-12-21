import { describe, expect, it } from "vitest";
import { barColour } from "./DifficultyBars";

describe("barColour", () => {
  it("uses the threshold colours", () => {
    expect(barColour(0.2)).toBe("#e40303");
    expect(barColour(0.5)).toBe("#f88600");
    expect(barColour(0.99)).toBe("#ffed00");
    expect(barColour(1)).toBe("#00c600");
  });
  it("handles boundaries", () => {
    expect(barColour(0)).toBe("#e40303");
    expect(barColour(0.25)).toBe("#f88600");
    expect(barColour(0.75)).toBe("#ffed00");
  });
});
