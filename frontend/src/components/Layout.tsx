import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams, useSearchParams } from "react-router";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { keys } from "../api/keys";
import { DATASET_POLL_MS, MAX_RSN_LENGTH, STALE_DAYS, sheetUrl } from "../constants";
import { ActivitySheet, BrowseActivitySheet } from "./ActivitySheet";
import { NewSlots } from "./NewSlots";
import { RefreshButton } from "./RefreshButton";
import { SlotSheet } from "./SlotSheet";
import { SyncBar } from "./SyncBar";

/** Dataset info; polls every few seconds while there is no data yet or an import is running. */
export function useDatasetInfo() {
  return useQuery({
    queryKey: keys.dataset,
    queryFn: api.dataset,
    refetchInterval: (q) => {
      const d = q.state.data;
      return d && (!d.active || d.refreshing) ? DATASET_POLL_MS : false;
    },
  });
}

function DatasetBanner() {
  const { data } = useDatasetInfo();
  if (!data) return null;
  const attempt = data.last_attempt;
  const failed = attempt?.ok === false;
  const when = attempt ? new Date(attempt.finished_at ?? attempt.started_at).toLocaleString() : "";
  if (!data.active) {
    return (
      <div className="banner" role="alert">
        {data.refreshing ? "No data loaded yet, importing the sheet..." : "No data loaded yet."}
        {failed && ` Last attempt failed (${when}): ${attempt?.error ?? "unknown error"}`}{" "}
        <RefreshButton label="Retry import" />
      </div>
    );
  }
  const ageMs = data.fetched_at ? Date.now() - new Date(data.fetched_at).getTime() : 0;
  const stale = ageMs > STALE_DAYS * 24 * 3600 * 1000;
  if (!failed && !stale) return null;
  return (
    <div className="banner" role="alert">
      {failed && `Latest sheet refresh failed (${when}): ${attempt?.error ?? "unknown error"}. `}
      {stale &&
        `Showing data fetched ${new Date(data.fetched_at as string).toLocaleDateString()}, more than ${STALE_DAYS} days ago.`}{" "}
      <RefreshButton label="Retry import" />
    </div>
  );
}

/** The activity or slot opened over the page, from ?activity= or ?slot=. */
function OpenSheet({ rsn }: { rsn: string | undefined }) {
  const [params, setParams] = useSearchParams();
  const activity = params.get("activity");
  const slot = params.get("slot");
  const browseIronman = params.get("ironman") === "true";
  const browse = useQuery({
    queryKey: keys.browse(browseIronman),
    queryFn: () => api.browseActivities(browseIronman),
    enabled: rsn === undefined && activity !== null,
    placeholderData: keepPreviousData,
  });
  const close = () => {
    const next = new URLSearchParams(params);
    next.delete("activity");
    next.delete("slot");
    setParams(next, { replace: true, preventScrollReset: true });
  };
  if (rsn === undefined) {
    const row = browse.data?.find((r) => r.name === activity);
    return row ? <BrowseActivitySheet key={row.name} row={row} onClose={close} /> : null;
  }
  if (activity !== null) return <ActivitySheet key={activity} rsn={rsn} name={activity} onClose={close} />;
  if (slot !== null) return <SlotSheet key={slot} rsn={rsn} itemId={Number(slot)} onClose={close} />;
  return null;
}

export default function Layout() {
  const { rsn } = useParams();
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const { data: dataset } = useDatasetInfo();
  const qc = useQueryClient();

  // A new sheet snapshot became active (first import finished, or the sheet changed):
  // refetch everything that depends on it so pages fill in without a reload.
  const seenDatasetId = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    if (!dataset) return;
    const prev = seenDatasetId.current;
    seenDatasetId.current = dataset.dataset_id;
    if (prev !== undefined && prev !== dataset.dataset_id) {
      void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "dataset" });
    }
  }, [dataset, qc]);

  const go = (e: FormEvent) => {
    e.preventDefault();
    const v = input.trim();
    if (v) {
      navigate(`/rsn/${encodeURIComponent(v)}`);
      setInput("");
    }
  };
  const base = rsn ? `/rsn/${encodeURIComponent(rsn)}` : null;

  return (
    <div className="app">
      <header className="header">
        <Link to="/" className="brand">
          <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
            <path d="M4 5c3-1.6 5.5-1.6 8 0 2.5-1.6 5-1.6 8 0v14c-3-1.6-5.5-1.6-8 0-2.5-1.6-5-1.6-8 0z M12 5v14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
          </svg>
          Collection Log Advisor
        </Link>
        <form onSubmit={go} className="rsn-switch">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={rsn ? `RSN: ${rsn}` : "Enter RSN"}
            aria-label="RSN"
            maxLength={MAX_RSN_LENGTH}
          />
          <button type="submit">Go</button>
        </form>
        <nav aria-label="Pages">
          {base ? (
            <>
              <NavLink to={base} end>
                Tonight
              </NavLink>
              <NavLink to={`${base}/chase`}>Chase</NavLink>
              <NavLink to={`${base}/activities`}>Activities</NavLink>
              <NavLink to={`${base}/slots`}>Log</NavLink>
              <NavLink to={`${base}/stats`}>Progress</NavLink>
              <NavLink to={`${base}/friends`}>Friends</NavLink>
              <NavLink to={`${base}/settings`}>Settings</NavLink>
            </>
          ) : (
            <NavLink to="/browse">Browse activities</NavLink>
          )}
        </nav>
      </header>
      <DatasetBanner />
      <main className="main">
        {rsn && <SyncBar key={rsn} rsn={rsn} />}
        {rsn && <NewSlots key={`new-${rsn}`} rsn={rsn} />}
        <Outlet />
        <OpenSheet rsn={rsn} />
      </main>
      <footer className="footer">
        <a href={sheetUrl(dataset?.sheet_id)} target="_blank" rel="noreferrer">
          Rates: Log Adviser by Main Mukkor, {dataset?.version ?? "unknown version"}
        </a>
        {" · "}
        <a href="https://oldschool.runescape.wiki/w/Collection_log/Table" target="_blank" rel="noreferrer">
          Percentages, names and prices: OSRS Wiki
        </a>{" "}
        (CC BY-NC-SA 3.0)
        {" · "}
        <a href="https://templeosrs.com" target="_blank" rel="noreferrer">
          Player logs: TempleOSRS
        </a>
      </footer>
    </div>
  );
}
