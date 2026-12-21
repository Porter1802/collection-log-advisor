import type {
  ActivityDetail,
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

export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, body: unknown) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `HTTP ${status}`;
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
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
};
