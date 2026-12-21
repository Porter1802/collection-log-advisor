export const keys = {
  dataset: ["dataset"] as const,
  rsns: ["rsns"] as const,
  browse: (ironman: boolean) => ["browse", ironman] as const,
  profile: (rsn: string) => ["rsn", rsn, "profile"] as const,
  activities: (rsn: string) => ["rsn", rsn, "activities"] as const,
  detail: (rsn: string, name: string) => ["rsn", rsn, "detail", name] as const,
  /** Everything computed for an RSN (activities, details, slots, stats). */
  rsnComputed: (rsn: string) => ["rsn", rsn] as const,
};
