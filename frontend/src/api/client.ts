import type {
  ActivityDetail,
  Compare,
  Drops,
  Hidden,
  Picks,
  Quests,
  ReferenceStatus,
  CooldownBody,
  NoDatasetBody,
  ActivityResult,
  DatasetInfo,
  KnownRsn,
  Orphans,
  Profile,
  RateOverrideIn,
  RateOverrideOut,
  RefreshOut,
  SlotRow,
  Stats,
  SyncStatus,
} from "./types";

function describeDetail(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      const msgs = d
        .map((x) =>
          x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : null,
        )
        .filter((m): m is string => m !== null);
      if (msgs.length) return msgs.join("; ");
    }
    return JSON.stringify(d);
  }
  return `HTTP ${status}`;
}

export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, body: unknown) {
    super(describeDetail(body, status));
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

/** 429 from POST /sync while the per-RSN cooldown is active. */
export function isCooldownError(e: unknown): e is ApiError & { body: CooldownBody } {
  return e instanceof ApiError && e.status === 429;
}

/** 503 from computed endpoints when no dataset has been imported yet. */
export function isNoDatasetError(e: unknown): e is ApiError & { body: NoDatasetBody } {
  return e instanceof ApiError && e.status === 503;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  // The backend rejects state-changing requests without this header (cross-site POST guard).
  const headers: Record<string, string> = { "X-Requested-With": "cla" };
  const init: RequestInit = { method, headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const res = await fetch(path, init);
  let parsed: unknown = undefined;
  if (res.status !== 204) {
    const text = await res.text();
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = text;
      }
    }
  }
  if (!res.ok) throw new ApiError(res.status, parsed);
  return parsed as T;
}

const enc = encodeURIComponent;
const rsnPath = (rsn: string) => `/api/rsn/${enc(rsn)}`;

export const api = {
  dataset: () => request<DatasetInfo>("GET", "/api/dataset"),
  refreshDataset: () => request<RefreshOut>("POST", "/api/dataset/refresh"),
  browseActivities: (ironman = false) =>
    request<ActivityResult[]>("GET", `/api/activities?ironman=${ironman}`),

  rsns: () => request<KnownRsn[]>("GET", "/api/rsns"),
  profile: (rsn: string) => request<Profile>("GET", rsnPath(rsn)),
  syncNow: (rsn: string) => request<{ sync: SyncStatus }>("POST", `${rsnPath(rsn)}/sync`),
  activities: (rsn: string) => request<ActivityResult[]>("GET", `${rsnPath(rsn)}/activities`),
  activityDetail: (rsn: string, name: string) =>
    request<ActivityDetail>("GET", `${rsnPath(rsn)}/activities/${enc(name)}`),
  slots: (rsn: string) => request<SlotRow[]>("GET", `${rsnPath(rsn)}/slots`),
  stats: (rsn: string) => request<Stats>("GET", `${rsnPath(rsn)}/stats`),
  setSettings: (rsn: string, isIronman: boolean) =>
    request<{ is_ironman: boolean }>("PUT", `${rsnPath(rsn)}/settings`, { is_ironman: isIronman }),
  setItemOverride: (rsn: string, itemId: number) =>
    request<void>("PUT", `${rsnPath(rsn)}/overrides/${itemId}`),
  clearItemOverride: (rsn: string, itemId: number) =>
    request<void>("DELETE", `${rsnPath(rsn)}/overrides/${itemId}`),
  setRate: (rsn: string, name: string, body: RateOverrideIn) =>
    request<RateOverrideOut>("PUT", `${rsnPath(rsn)}/rates/${enc(name)}`, body),
  clearRate: (rsn: string, name: string) =>
    request<void>("DELETE", `${rsnPath(rsn)}/rates/${enc(name)}`),
  orphans: (rsn: string) => request<Orphans>("GET", `${rsnPath(rsn)}/orphans`),

  reference: () => request<ReferenceStatus>("GET", "/api/reference"),
  picks: (rsn: string, hours: number) =>
    request<Picks>("GET", `${rsnPath(rsn)}/picks?hours=${hours}`),
  setGoal: (rsn: string, kind: "slot" | "activity", ref: string | number, on: boolean) =>
    request<void>(on ? "PUT" : "DELETE", `${rsnPath(rsn)}/goals/${kind}/${enc(String(ref))}`),
  hidden: (rsn: string) => request<Hidden>("GET", `${rsnPath(rsn)}/hidden`),
  setHidden: (rsn: string, name: string, on: boolean) =>
    request<void>(on ? "PUT" : "DELETE", `${rsnPath(rsn)}/hidden/${enc(name)}`),
  setProgress: (rsn: string, activity: string, itemId: number, done: number | null) =>
    request<void>("PUT", `${rsnPath(rsn)}/progress`, { activity, item_id: itemId, done }),
  quests: (rsn: string) => request<Quests>("GET", `${rsnPath(rsn)}/quests`),
  setQuests: (rsn: string, missing: string[]) =>
    request<void>("PUT", `${rsnPath(rsn)}/quests`, { missing }),
  drops: (rsn: string) => request<Drops>("GET", `${rsnPath(rsn)}/drops`),
  compare: (rsn: string, other: string) =>
    request<Compare>("GET", `${rsnPath(rsn)}/compare/${enc(other)}`),
};
