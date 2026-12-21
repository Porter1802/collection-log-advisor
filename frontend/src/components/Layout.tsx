import { useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { SHEET_URL, STALE_DAYS } from "../constants";

function DatasetBanner() {
  const { data } = useQuery({ queryKey: ["dataset"], queryFn: api.dataset });
  if (!data) return null;
  const attempt = data.last_attempt;
  const failed = attempt?.ok === false;
  const when = attempt ? new Date(attempt.finished_at ?? attempt.started_at).toLocaleString() : "";
  if (!data.active) {
    return (
      <div className="banner" role="alert">
        No data loaded yet.
        {failed && ` Last attempt failed (${when}): ${attempt?.error ?? "unknown error"}`}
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
        `Showing data fetched ${new Date(data.fetched_at as string).toLocaleDateString()}, more than ${STALE_DAYS} days ago.`}
    </div>
  );
}

export default function Layout() {
  const { rsn } = useParams();
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const { data: dataset } = useQuery({ queryKey: ["dataset"], queryFn: api.dataset });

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
        <a href={SHEET_URL} target="_blank" rel="noreferrer">
          Data: Log Adviser by Main Mukkor, {dataset?.version ?? "unknown version"}
        </a>
      </footer>
    </div>
  );
}
