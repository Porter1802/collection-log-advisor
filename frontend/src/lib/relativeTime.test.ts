import { describe, expect, it } from "vitest";
import { relativeTime } from "./relativeTime";

const now = Date.parse("2026-12-21T12:00:00Z");
const ago = (s: number) => new Date(now - s * 1000).toISOString();

describe("relativeTime", () => {
  it("handles small and large spans", () => {
    expect(relativeTime(ago(10), now)).toBe("just now");
    expect(relativeTime(ago(60), now)).toBe("1 min ago");
    expect(relativeTime(ago(180), now)).toBe("3 min ago");
    expect(relativeTime(ago(3600), now)).toBe("1 hour ago");
    expect(relativeTime(ago(5 * 3600), now)).toBe("5 hours ago");
    expect(relativeTime(ago(2 * 86400), now)).toBe("2 days ago");
    expect(relativeTime(ago(90 * 86400), now)).toBe("3 months ago");
  });
  it("never reads 0 hours or 60 min near the hour boundary", () => {
    expect(relativeTime(ago(3570), now)).toBe("59 min ago");
    expect(relativeTime(ago(3599), now)).toBe("59 min ago");
    expect(relativeTime(ago(3600), now)).toBe("1 hour ago");
    expect(relativeTime(ago(45), now)).toBe("1 min ago");
  });
  it("clamps future and handles null", () => {
    expect(relativeTime(ago(-500), now)).toBe("just now");
    expect(relativeTime(null, now)).toBe("never");
  });
});
