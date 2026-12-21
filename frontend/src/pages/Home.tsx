import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { keys } from "../api/keys";
import { api } from "../api/client";
import { MAX_RSN_LENGTH } from "../constants";

export default function Home() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const rsns = useQuery({ queryKey: ["rsns"], queryFn: api.rsns });
  const dataset = useQuery({ queryKey: keys.dataset, queryFn: api.dataset });

  const go = (e: FormEvent) => {
    e.preventDefault();
    const v = input.trim();
    if (v) navigate(`/rsn/${encodeURIComponent(v)}`);
  };

  return (
    <section>
      <h1>Collection Log Advisor</h1>
      <form onSubmit={go} className="rsn-form">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Your RSN"
          aria-label="RSN"
          maxLength={MAX_RSN_LENGTH}
          autoFocus
        />
        <button type="submit">Open</button>
      </form>
      <p>
        <Link to="/browse">Browse without an RSN</Link>
      </p>
      <h2>Recent RSNs</h2>
      {rsns.isLoading && <p>Loading...</p>}
      {rsns.isError && <p>Could not load recent RSNs.</p>}
      {rsns.data && rsns.data.length === 0 && <p>None yet.</p>}
      <ul>
        {rsns.data?.map((r) => (
          <li key={r.rsn_key}>
            <Link to={`/rsn/${encodeURIComponent(r.display_name)}`}>{r.display_name}</Link>
            {r.is_ironman && " (ironman)"}
          </li>
        ))}
      </ul>
      <p className="muted">
        Dataset:{" "}
        {dataset.data?.active
          ? `${dataset.data.version ?? "unknown"}${dataset.data.date ? ` (${dataset.data.date})` : ""}`
          : "none loaded"}
      </p>
    </section>
  );
}
