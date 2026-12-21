import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { keys } from "../api/keys";
import { api } from "../api/client";
import { MAX_RSN_LENGTH } from "../constants";
import { relativeTime } from "../lib/relativeTime";

export default function Home() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const rsns = useQuery({ queryKey: keys.rsns, queryFn: api.rsns });

  const go = (e: FormEvent) => {
    e.preventDefault();
    const v = input.trim();
    if (v) navigate(`/rsn/${encodeURIComponent(v)}`);
  };

  return (
    <section className="home">
      <h1>What should I do tonight?</h1>
      <p className="lead">Tell me how long you've got and I'll find a collection log slot worth chasing.</p>
      <form onSubmit={go} className="rsn-form">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Your RSN"
          aria-label="Your RSN"
          maxLength={MAX_RSN_LENGTH}
          autoFocus
        />
        <button type="submit">Open</button>
      </form>
      {rsns.isError && <p className="error">Could not load recent players.</p>}
      {rsns.data && rsns.data.length > 0 && (
        <ul className="profiles">
          {rsns.data.map((r) => (
            <li key={r.rsn_key}>
              <Link to={`/rsn/${encodeURIComponent(r.display_name)}`} className="profile">
                <strong>{r.display_name}</strong>
                {r.is_ironman && <span className="tag">ironman</span>}
                <span className="muted">opened {relativeTime(r.last_viewed_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p>
        <Link to="/browse">Browse without an RSN</Link>
      </p>
    </section>
  );
}
