export const keys = {
  dataset: ["dataset"] as const,
  rsns: ["rsns"] as const,
  browse: (ironman: boolean) => ["browse", ironman] as const,
  profile: (rsn: string) => ["rsn", rsn, "profile"] as const,
  activities: (rsn: string) => ["rsn", rsn, "activities"] as const,
  slots: (rsn: string) => ["rsn", rsn, "slots"] as const,
  stats: (rsn: string) => ["rsn", rsn, "stats"] as const,
  orphans: (rsn: string) => ["rsn", rsn, "orphans"] as const,
  detail: (rsn: string, name: string) => ["rsn", rsn, "detail", name] as const,
  reference: ["reference"] as const,
  picks: (rsn: string, hours: number) => ["rsn", rsn, "picks", hours] as const,
  hidden: (rsn: string) => ["rsn", rsn, "hidden"] as const,
  quests: (rsn: string) => ["rsn", rsn, "quests"] as const,
  drops: (rsn: string) => ["rsn", rsn, "drops"] as const,
  /** Filed under the other player, so their first sync finishing refreshes it. */
  compare: (rsn: string, other: string) => ["rsn", other, "compare", rsn] as const,
  /** Everything computed for an RSN (activities, details, slots, stats). */
  rsnComputed: (rsn: string) => ["rsn", rsn] as const,
};
