import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isCooldownError } from "../api/client";
import { keys } from "../api/keys";
import { relativeTime } from "../lib/relativeTime";

export const TEMPLE_HELP_URL = "https://templeosrs.com/faq.php#FAQ_23";

export function SyncBar({ rsn }: { rsn: string }) {
  const qc = useQueryClient();
  const profile = useQuery({
    queryKey: keys.profile(rsn),
    queryFn: () => api.profile(rsn),
    refetchInterval: (q) => (q.state.data?.sync.syncing ? 2000 : false),
  });
  const syncing = profile.data?.sync.syncing ?? false;
  const wasSyncing = useRef(false);
  useEffect(() => {
    if (wasSyncing.current && !syncing) {
      void qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) });
    }
    wasSyncing.current = syncing;
  }, [syncing, qc, rsn]);

  const syncNow = useMutation({
    mutationFn: () => api.syncNow(rsn),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.profile(rsn) }),
  });
  const setIronman = useMutation({
    mutationFn: (v: boolean) => api.setSettings(rsn, v),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) }),
  });

  if (profile.isError) {
    return <div className="syncbar warn">Could not load profile: {profile.error.message}</div>;
  }
  const p = profile.data;
  if (!p) return <div className="syncbar muted">Loading profile...</div>;
  const s = p.sync;
  const cooling = syncNow.isError && isCooldownError(syncNow.error);

  let text;
  let warn = false;
  if (s.state === "fresh") text = `Synced ${relativeTime(s.synced_at)}`;
  else if (s.state === "fallback") {
    warn = true;
    text = `Showing log from ${relativeTime(s.synced_at)} — Temple unavailable: ${s.error ?? "unknown error"}`;
  } else {
    warn = true;
    text = (
      <>
        No log available — {s.error ?? (syncing ? "fetching from Temple" : "unknown error")}{" "}
        <a href={TEMPLE_HELP_URL} target="_blank" rel="noreferrer">
          How to set up Temple sync
        </a>
      </>
    );
  }

  return (
    <div className={`syncbar${warn ? " warn" : ""}`}>
      <span className="sync-text">{text}</span>
      {syncing && <span className="muted">Syncing...</span>}
      <button type="button" disabled={syncing || syncNow.isPending} onClick={() => syncNow.mutate()}>
        Sync now
      </button>
      {cooling && <span className="muted">{syncNow.error?.message}</span>}
      {syncNow.isError && !cooling && <span className="error">{syncNow.error.message}</span>}
      <label className="toggle">
        <input
          type="checkbox"
          checked={p.is_ironman}
          disabled={setIronman.isPending}
          onChange={(e) => {
            setIronman.mutate(e.target.checked, {
              onSuccess: () => qc.invalidateQueries({ queryKey: keys.profile(rsn) }),
            });
          }}
        />{" "}
        Ironman
      </label>
    </div>
  );
}
