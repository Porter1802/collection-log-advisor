// Mirrors backend/cla/api/schemas.py (snake_case as returned).
export type Category = "neither" | "independent" | "exact" | "exact_independent";

export interface Attempt {
  started_at: string;
  finished_at: string | null;
  ok: boolean | null;
  error: string | null;
}

export interface DatasetInfo {
  /** Changes whenever a different sheet snapshot becomes active. */
  dataset_id: number | null;
  sheet_id: string;
  version: string | null;
  date: string | null;
  fetched_at: string | null;
  active: boolean;
  last_attempt: Attempt | null;
  refreshing: boolean;
}

export interface RefreshOut {
  attempt_id: number;
}

export interface SyncStatus {
  state: "fresh" | "fallback" | "never";
  synced_at: string | null;
  error: string | null;
  syncing: boolean;
}

export interface Profile {
  rsn_key: string;
  display_name: string;
  is_ironman: boolean;
  sync: SyncStatus;
}

export interface KnownRsn {
  rsn_key: string;
  display_name: string;
  is_ironman: boolean;
  last_viewed_at: string | null;
}

export interface ActivityResult {
  idx: number;
  name: string;
  cph: number | null;
  extra_hours: number;
  cph_is_custom: boolean;
  extra_is_custom: boolean;
  started: boolean;
  done: boolean;
  time_next_hours: number | null;
  time_next_sheet_hours: number | null;
  fastest_item_id: number | null;
  fastest_slot: string | null;
  easiest_item_id: number | null;
  easiest_slot: string | null;
  difficulty: number | null;
  slots_left: number;
  slots_total: number;
  /** Fraction 0..1 (not a percentage); render with formatPct. */
  pct_complete: number;
  tags: string[];
  hidden: boolean;
  goal: boolean;
  /** Why this player can't do it yet, e.g. "Slayer 85 (you have 71)". Empty = no known reason. */
  blocked: string[];
}

export interface ItemDetail {
  item_id: number;
  name: string;
  category: Category;
  k: number;
  difficulty: number;
  state: "completed" | "active" | "locked";
  requires_previous: boolean;
  done_towards: number;
  done_is_manual: boolean;
  completion_pct: number | null;
  price: number | null;
  goal: boolean;
}

export interface ActivityDetail {
  result: ActivityResult;
  items: ItemDetail[];
  default_cph: number | null;
  default_extra_hours: number;
  notes: string;
  source: string;
}

export interface DifficultyStat {
  difficulty: number;
  count: number;
  completed: number;
  cum_count: number;
  cum_completed: number;
}

export interface Stats {
  completed: number;
  total: number;
  by_difficulty: DifficultyStat[];
}

export interface SlotRow {
  item_id: number;
  name: string;
  difficulty: number;
  completed: boolean;
  source: "temple" | "override" | null;
  overridden: boolean;
  activity_count: number;
  /** Expected hours by the best route; null if owned or no known rate. */
  hours: number | null;
  /** Outstanding slots only, best route first. */
  activities: string[];
  /** An earlier tier has to come first (its time is included in `hours`). */
  locked: boolean;
  /** Collection log sections, from the wiki. */
  tabs: string[];
  /** % of WikiSync players who have it; null = the wiki has no figure. */
  completion_pct: number | null;
  price: number | null;
  goal: boolean;
  /** Every route is hidden or needs something this player doesn't have. */
  blocked: boolean;
  obtained_at: string | null;
}

export interface RateOverrideIn {
  cph: number | null;
  extra_hours: number | null;
}

export interface RateOverrideOut {
  activity_name: string;
  cph: number | null;
  extra_hours: number | null;
}

export interface Orphans {
  rates: { activity_name: string; cph: number | null; extra_hours: number | null }[];
  items: { item_id: number }[];
}

/** 503 body when no dataset is loaded. */
export interface NoDatasetBody {
  detail: string;
  last_attempt: Attempt | null;
}

/** 429 body on sync cooldown. */
export interface CooldownBody {
  detail: string;
  sync: SyncStatus;
}

export interface Pick {
  kind: "quick" | "catchup" | "rare" | "goal";
  activity: string;
  item_id: number;
  item_name: string;
  hours: number;
  chance: number;
  share: number;
  any_slot: boolean;
  completion_pct: number | null;
  slots_left: number;
  /** The sheet's own note on the activity, or "". */
  note: string;
  expected: number;
}

export interface Picks {
  hours: number;
  has_completion: boolean;
  quick: Pick[];
  catchup: Pick[];
  rare: Pick[];
  goals: Pick[];
}

export interface Hidden {
  hidden: string[];
  blocked: Record<string, string[]>;
}

export interface Quests {
  quests: string[];
  missing: string[];
}

export interface Drop {
  item_id: number;
  name: string;
  at: string;
  completion_pct: number | null;
}

export interface Drops {
  tracked_since: string | null;
  week: number;
  month: number;
  year: number;
  months: { month: string; count: number }[];
  recent: Drop[];
}

export interface CompareSlot {
  item_id: number;
  name: string;
  hours: number | null;
  activity: string | null;
  completion_pct: number | null;
}

export interface Compare {
  me: string;
  them: string;
  my_total: number;
  their_total: number;
  both: number;
  total: number;
  only_them: CompareSlot[];
  only_me: CompareSlot[];
}

export interface ReferenceStatus {
  completion_count: number;
  completion_updated_at: string | null;
  wiki_fetched_at: string | null;
  prices_fetched_at: string | null;
  errors: Record<string, string>;
}
