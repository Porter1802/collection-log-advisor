import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { keys } from "../api/keys";
import { DATASET_POLL_MS, MAX_RSN_LENGTH, STALE_DAYS, sheetUrl } from "../constants";
import { RefreshButton } from "./RefreshButton";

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
        <nav>
          <NavLink to={base ?? "/browse"} end>
            Activities
          </NavLink>
          {base && <NavLink to={`${base}/slots`}>Slots</NavLink>}
          {base && <NavLink to={`${base}/stats`}>Stats</NavLink>}
          {base && <NavLink to={`${base}/settings`}>Settings</NavLink>}
        </nav>
      </header>
      <DatasetBanner />
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">
        <a href={sheetUrl(dataset?.sheet_id)} target="_blank" rel="noreferrer">
          Data: Log Adviser by Main Mukkor, {dataset?.version ?? "unknown version"}
        </a>
      </footer>
    </div>
  );
}
