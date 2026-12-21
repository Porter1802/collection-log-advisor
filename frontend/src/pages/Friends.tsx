import { useState, type FormEvent } from "react";
import { useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ApiError, api } from "../api/client";
import { keys } from "../api/keys";
import type { CompareSlot } from "../api/types";
import { SyncBar } from "../components/SyncBar";
import { ItemIcon, OpenLink, Rarity } from "../components/ui";
import { MAX_RSN_LENGTH } from "../constants";
import { friendlyHours } from "../lib/friendly";
import { useStored } from "../lib/stored";

const SHOWN = 50;
const norm = (s: string) => s.trim().toLowerCase().replace(/[_-]/g, " ");

export default function Friends() {
  const { rsn = "" } = useParams();
  const [other, setOther] = useStored("cla:friend", "");
  const [input, setInput] = useState("");
  const rsns = useQuery({ queryKey: keys.rsns, queryFn: api.rsns });
  const on = other !== "" && norm(other) !== norm(rsn);
  const compare = useQuery({
    queryKey: keys.compare(rsn, other),
    queryFn: () => api.compare(rsn, other),
    enabled: on,
  });
  const waiting = compare.error instanceof ApiError && compare.error.status === 404;
  const c = compare.data;
  const others = (rsns.data ?? []).filter((r) => norm(r.display_name) !== norm(rsn));

  const go = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) setOther(input.trim());
    setInput("");
  };

  return (
    <section>
      <h1>Compare with a friend</h1>
      <form onSubmit={go} className="rsn-form">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Friend's RSN"
          aria-label="Friend's RSN"
          maxLength={MAX_RSN_LENGTH}
        />
        <button type="submit">Compare</button>
      </form>
      {others.length > 0 && (
        <div className="chips">
          {others.map((r) => (
            <button
              key={r.rsn_key}
              type="button"
              className={`chip ${norm(other) === norm(r.display_name) ? "include" : ""}`}
              onClick={() => setOther(r.display_name)}
            >
              {r.display_name}
            </button>
          ))}
        </div>
      )}
      {!on && <p className="muted">They need a TempleOSRS collection log too.</p>}
      {on && <SyncBar key={other} rsn={other} />}
      {compare.isError && !waiting && <p className="error">{compare.error.message}</p>}
      {c && (
        <>
          <div className="versus">
            <span>
              <strong>{c.my_total.toLocaleString("en")}</strong> {c.me}
            </span>
            <span className="muted">{c.both.toLocaleString("en")} in common</span>
            <span>
              <strong>{c.their_total.toLocaleString("en")}</strong> {c.them}
            </span>
          </div>
          <div className="columns two">
            <Side title={`${c.them} has, you don't`} note="Quickest for you first." rows={c.only_them} />
            <Side title={`You have, ${c.them} doesn't`} note="Quickest for them first." rows={c.only_me} />
          </div>
        </>
      )}
    </section>
  );
}

function Side({ title, note, rows }: { title: string; note: string; rows: CompareSlot[] }) {
  return (
    <section className="panel">
      <h2>
        {title} <span className="muted">{rows.length}</span>
      </h2>
      <p className="muted">{rows.length ? note : "Nothing."}</p>
      <ul className="list">
        {rows.slice(0, SHOWN).map((r) => (
          <li key={r.item_id}>
            <ItemIcon id={r.item_id} />
            <div className="grow">
              <OpenLink slot={r.item_id}>{r.name}</OpenLink>
              <div className="muted">
                {friendlyHours(r.hours)}
                {r.activity && ` · ${r.activity}`}
              </div>
            </div>
            <Rarity pct={r.completion_pct} />
          </li>
        ))}
      </ul>
      {rows.length > SHOWN && <p className="muted">and {rows.length - SHOWN} more</p>}
    </section>
  );
}
