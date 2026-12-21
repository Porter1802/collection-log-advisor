import type { Drops } from "../api/types";

/**
 * Which drops to celebrate, given the newest one already shown on this device.
 * `seen === null` means a first visit: remember where we are, celebrate nothing.
 */
export function newSince(drops: Drops, seen: string | null): { fresh: Drops["recent"]; seen: string | null } {
  if (drops.tracked_since === null) return { fresh: [], seen };
  const newest = drops.recent[0]?.at ?? "";
  if (seen === null) return { fresh: [], seen: newest };
  return { fresh: drops.recent.filter((d) => d.at > seen), seen: newest > seen ? newest : seen };
}
