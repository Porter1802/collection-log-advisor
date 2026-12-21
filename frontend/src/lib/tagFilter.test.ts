import { describe, expect, it } from "vitest";
import { cycleTag, matchesTags } from "./tagFilter";

describe("tagFilter", () => {
  it("cycles off -> include -> exclude -> off", () => {
    const s = cycleTag(cycleTag(new Map(), "pvp"), "pvp");
    expect(s.get("pvp")).toBe("exclude");
    expect(matchesTags(["boss", "pvp"], s)).toBe(false);
    expect(cycleTag(s, "pvp").has("pvp")).toBe(false);
  });
  it("includes and excludes", () => {
    expect(matchesTags(["boss"], cycleTag(new Map(), "boss"))).toBe(true);
    expect(matchesTags(["skilling"], cycleTag(new Map(), "boss"))).toBe(false);
  });
});
