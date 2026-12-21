export type TagState = Map<string, "include" | "exclude">;

/** off -> include -> exclude -> off */
export function cycleTag(state: TagState, tag: string): TagState {
  const next: TagState = new Map(state);
  const cur = next.get(tag);
  if (cur === undefined) next.set(tag, "include");
  else if (cur === "include") next.set(tag, "exclude");
  else next.delete(tag);
  return next;
}

/** All included tags must be present; no excluded tag may be present. */
export function matchesTags(tags: string[], state: TagState): boolean {
  for (const [tag, mode] of state) {
    const has = tags.includes(tag);
    if (mode === "include" && !has) return false;
    if (mode === "exclude" && has) return false;
  }
  return true;
}
