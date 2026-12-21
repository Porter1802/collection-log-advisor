import { useState } from "react";
import { Link, useParams } from "react-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, isNoDatasetError } from "../api/client";
import { useActivities, useSetGoal, useSetHidden } from "../api/hooks";
import { keys } from "../api/keys";
import type { Pick } from "../api/types";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { PickCard, outlook } from "../components/PickCard";
import { ItemIcon, OpenLink, PinButton, Rarity, Ring } from "../components/ui";
import { friendlyHours } from "../lib/friendly";
import { relativeTime } from "../lib/relativeTime";
import { useStored } from "../lib/stored";

const SESSIONS = [
  { hours: 0.5, label: "30 min", text: "30 min" },
  { hours: 1, label: "1 hour", text: "an hour" },
  { hours: 3, label: "3 hours", text: "3 hours" },
];
const KINDS = ["quick", "catchup", "rare"] as const;
type Kind = (typeof KINDS)[number];

const EMPTY: Record<Kind, string> = {
  quick: "Nothing left to suggest. Check what you've hidden in Settings.",
  catchup: "Nothing here: you have the common slots covered.",
  rare: "No rare slot fits a session this short. Try a longer one.",
};

export default function Tonight() {
  const { rsn = "" } = useParams();
  const [hours, setHours] = useStored("cla:session", 1);
  const [turn, setTurn] = useState<Record<Kind, number>>({ quick: 0, catchup: 0, rare: 0 });
  const [undo, setUndo] = useState<string | null>(null);
  const picks = useQuery({
    queryKey: keys.picks(rsn, hours),
    queryFn: () => api.picks(rsn, hours),
    placeholderData: keepPreviousData,
  });
  const stats = useQuery({ queryKey: keys.stats(rsn), queryFn: () => api.stats(rsn) });
  const drops = useQuery({ queryKey: keys.drops(rsn), queryFn: () => api.drops(rsn) });
  const activities = useActivities(rsn);
  const setGoal = useSetGoal(rsn);
  const setHidden = useSetHidden(rsn);

  if (picks.isError && isNoDatasetError(picks.error)) return <NoDatasetNotice />;

  const session = SESSIONS.find((s) => s.hours === hours) ?? SESSIONS[1];
  const base = `/rsn/${encodeURIComponent(rsn)}`;
  const pickOf = (k: Kind): Pick | undefined => {
    const list = picks.data?.[k] ?? [];
    return list[turn[k] % Math.max(1, list.length)];
  };
  // Two cards never send you to the same place.
  const shown = new Map<Kind, Pick | undefined>();
  for (const k of KINDS) {
    const taken = [...shown.values()].map((p) => p?.activity);
    const list = picks.data?.[k] ?? [];
    let p = pickOf(k);
    for (let i = 1; p && taken.includes(p.activity) && i < list.length; i++) {
      p = list[(turn[k] + i) % list.length];
    }
    shown.set(k, p);
  }
  const reroll = (k: Kind) => {
    const list = picks.data?.[k] ?? [];
    const at = list.findIndex((p) => p === shown.get(k));
    setTurn((t) => ({ ...t, [k]: (at + 1) % Math.max(1, list.length) }));
  };
  const hide = (name: string) => {
    setHidden.mutate({ name, on: true });
    setUndo(name);
  };
  const s = stats.data;
  const almost = (activities.data ?? [])
    .filter((a) => a.slots_left === 1 && a.slots_total > 1 && !a.hidden && !a.blocked.length && a.time_next_hours !== null)
    .sort((a, b) => a.time_next_hours! - b.time_next_hours!)
    .slice(0, 6);

  return (
    <section>
      <div className="hero">
        <div>
          <h1>How long have you got?</h1>
          <div className="segmented" role="group" aria-label="Session length">
            {SESSIONS.map((x) => (
              <button
                key={x.hours}
                type="button"
                aria-pressed={x.hours === hours}
                onClick={() => {
                  setHours(x.hours);
                  setTurn({ quick: 0, catchup: 0, rare: 0 });
                }}
              >
                {x.label}
              </button>
            ))}
          </div>
        </div>
        {s && (
          <Link to={`${base}/stats`} className="hero-total">
            <Ring fraction={s.total ? s.completed / s.total : 0} size={84}>
              {s.total ? Math.floor((s.completed / s.total) * 100) : 0}%
            </Ring>
            <span>
              <strong>
                {s.completed.toLocaleString("en")} of {s.total.toLocaleString("en")}
              </strong>
              <span className="muted">
                {drops.data && drops.data.week > 0 ? `${drops.data.week} new this week` : "slots in your log"}
              </span>
            </span>
          </Link>
        )}
      </div>

      {picks.isLoading && <p>Finding something to do...</p>}
      {picks.isError && <p className="error">{picks.error.message}</p>}
      {undo && (
        <p className="notice" role="status">
          I won't suggest "{undo}" again.{" "}
          <button
            type="button"
            className="ghost"
            onClick={() => {
              setHidden.mutate({ name: undo, on: false });
              setUndo(null);
            }}
          >
            Undo
          </button>
        </p>
      )}
      {picks.data && (
        <div className="picks">
          {KINDS.map((k) => (
            <PickCard
              key={k}
              kind={k}
              pick={shown.get(k)}
              session={session.text}
              empty={
                k !== "quick" && !picks.data.has_completion
                  ? "Waiting for the wiki's completion percentages. Check back in a minute."
                  : EMPTY[k]
              }
              canReroll={picks.data[k].length > 1}
              onReroll={() => reroll(k)}
              onHide={hide}
              onPin={(p) =>
                setGoal.mutate(
                  p.any_slot
                    ? { kind: "activity", ref: p.activity, on: true }
                    : { kind: "slot", ref: p.item_id, on: true },
                )
              }
            />
          ))}
        </div>
      )}
      <p className="more">
        <Link to={`${base}/chase`}>More slots worth chasing</Link>
        <Link to={`${base}/activities`}>Every activity, ranked</Link>
      </p>

      <div className="columns">
        <section className="panel">
          <h2>Goals</h2>
          {picks.data && picks.data.goals.length === 0 && (
            <p className="muted">Pin a slot or activity with ☆ and it'll wait for you here.</p>
          )}
          <ul className="list">
            {picks.data?.goals.map((g) => (
              <li key={`${g.activity}-${g.any_slot ? "a" : g.item_id}`}>
                <ItemIcon id={g.item_id} />
                <div className="grow">
                  {g.any_slot ? (
                    <OpenLink activity={g.activity}>{g.activity}</OpenLink>
                  ) : (
                    <OpenLink slot={g.item_id}>{g.item_name}</OpenLink>
                  )}
                  <div className="muted">
                    {friendlyHours(g.hours)} · {outlook(g, session.text)}
                  </div>
                </div>
                <PinButton
                  on
                  name={g.any_slot ? g.activity : g.item_name}
                  onToggle={() =>
                    setGoal.mutate(
                      g.any_slot
                        ? { kind: "activity", ref: g.activity, on: false }
                        : { kind: "slot", ref: g.item_id, on: false },
                    )
                  }
                />
              </li>
            ))}
          </ul>
        </section>

        <section className="panel">
          <h2>One slot to go</h2>
          {activities.data && almost.length === 0 && <p className="muted">Nothing is that close yet.</p>}
          <ul className="list">
            {almost.map((a) => (
              <li key={a.name}>
                {a.fastest_item_id !== null && <ItemIcon id={a.fastest_item_id} />}
                <div className="grow">
                  <OpenLink activity={a.name}>{a.name}</OpenLink>
                  <div className="muted">
                    {a.fastest_slot} · {friendlyHours(a.time_next_hours)}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel">
          <h2>Latest drops</h2>
          {drops.data && drops.data.recent.length === 0 && (
            <p className="muted">New slots show up here after your next Temple sync.</p>
          )}
          <ul className="list">
            {drops.data?.recent.slice(0, 6).map((d) => (
              <li key={d.item_id}>
                <ItemIcon id={d.item_id} />
                <div className="grow">
                  <OpenLink slot={d.item_id}>{d.name}</OpenLink>
                  <div className="muted">{relativeTime(d.at)}</div>
                </div>
                <Rarity pct={d.completion_pct} />
              </li>
            ))}
          </ul>
        </section>
      </div>
    </section>
  );
}
