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
}

export interface ItemDetail {
  item_id: number;
  name: string;
  category: Category;
  k: number;
  difficulty: number;
  state: "completed" | "active" | "locked";
  requires_previous: boolean;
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
