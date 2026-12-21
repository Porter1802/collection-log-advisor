import { describe, expect, it } from "vitest";
import { chancePct, friendlyHours, gp, rarityBand, rarityText } from "./friendly";

describe("friendlyHours", () => {
  it.each([
    [null, "no known rate"],
    [0, "<1 min"],
    [0.2, "12 min"],
    [0.999, "1 h"],
    [1.3333, "1 h 20 min"],
    [2, "2 h"],
    [14.4, "14 h"],
    [72, "3 days"],
  ])("%s -> %s", (h, s) => expect(friendlyHours(h)).toBe(s));
});

describe("chancePct", () => {
  it.each([
    [0, "0%"],
    [0.004, "<1%"],
    [0.625, "63%"],
    [0.998, "99%"],
    [1, "100%"],
  ])("%s -> %s", (p, s) => expect(chancePct(p)).toBe(s));
});

describe("gp", () => {
  it.each([
    [950, "950"],
    [1500, "1.5k"],
    [999_900, "1m"],
    [23_400_000, "23m"],
    [1_600_000_000, "1.6b"],
  ])("%s -> %s", (n, s) => expect(gp(n)).toBe(s));
});

describe("rarity", () => {
  it("keeps missing separate from very rare", () => {
    expect(rarityBand(null)).toBe("unknown");
    expect(rarityText(null)).toBe("unknown");
    expect(rarityBand(0)).toBe("mythic");
    expect(rarityText(0)).toBe("<0.1%");
  });
  it("uses the wiki's cut-offs", () => {
    expect([0.1, 9.9, 10, 25, 50].map(rarityBand)).toEqual(["rare", "rare", "uncommon", "common", "everyone"]);
    expect(rarityText(1.3)).toBe("1.3%");
    expect(rarityText(52.7)).toBe("53%");
  });
});
