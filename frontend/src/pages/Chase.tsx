import { useMemo } from "react";
import { useParams } from "react-router";
import { isNoDatasetError } from "../api/client";
import { useSetGoal, useSlots } from "../api/hooks";
import type { SlotRow } from "../api/types";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { ItemIcon, OpenLink, PinButton, Rarity } from "../components/ui";
import { friendlyHours, gp } from "../lib/friendly";
import { useStored } from "../lib/stored";

type Mode = "catchup" | "rare" | "unknown";
const MODES: { id: Mode; label: string; steps: number[] }[] = [
  { id: "catchup", label: "Catch-up", steps: [50, 30, 20, 10] },
  { id: "rare", label: "Rare but quick", steps: [10, 5, 2, 1] },
  { id: "unknown", label: "Too new to know", steps: [] },
];
const TIMES = [
  { v: 0, label: "Any time" },
  { v: 1, label: "Under 1 h" },
  { v: 5, label: "Under 5 h" },
  { v: 20, label: "Under 20 h" },
  { v: 100, label: "Under 100 h" },
];
const MAX_ROWS = 100;

export function chaseRows(rows: SlotRow[], mode: Mode, pct: number, maxHours: number): SlotRow[] {
  return rows
    .filter((r) => {
      if (r.completed || r.blocked || r.hours === null) return false;
      if (maxHours && r.hours > maxHours) return false;
      if (mode === "unknown") return r.completion_pct === null;
      if (r.completion_pct === null) return false;
      return mode === "catchup" ? r.completion_pct >= pct : r.completion_pct < pct;
    })
    .sort((a, b) => a.hours! - b.hours! || a.name.localeCompare(b.name));
}

export default function Chase() {
  const { rsn = "" } = useParams();
  const slots = useSlots(rsn);
  const setGoal = useSetGoal(rsn);
  const [mode, setMode] = useStored<Mode>("cla:chase:mode", "catchup");
  const [catchPct, setCatchPct] = useStored("cla:chase:catchup", 30);
  const [rarePct, setRarePct] = useStored("cla:chase:rare", 5);
  const [maxHours, setMaxHours] = useStored("cla:chase:time", 0);
  const current = MODES.find((m) => m.id === mode)!;
  const pct = mode === "rare" ? rarePct : catchPct;
  const rows = useMemo(
    () => chaseRows(slots.data ?? [], mode, pct, maxHours),
    [slots.data, mode, pct, maxHours],
  );

  if (slots.isError && isNoDatasetError(slots.error)) return <NoDatasetNotice />;

  return (
    <section>
      <h1>Worth chasing</h1>
      <div className="filters">
        <div className="segmented" role="group" aria-label="List">
          {MODES.map((m) => (
            <button key={m.id} type="button" aria-pressed={m.id === mode} onClick={() => setMode(m.id)}>
              {m.label}
            </button>
          ))}
        </div>
        {current.steps.length > 0 && (
          <label>
            {mode === "rare" ? "Fewer than" : "At least"}{" "}
            <select
              value={pct}
              onChange={(e) => (mode === "rare" ? setRarePct : setCatchPct)(Number(e.target.value))}
            >
              {current.steps.map((s) => (
                <option key={s} value={s}>
                  {s}%
                </option>
              ))}
            </select>{" "}
            of players have it
          </label>
        )}
        <label>
          Time{" "}
          <select value={maxHours} onChange={(e) => setMaxHours(Number(e.target.value))}>
            {TIMES.map((t) => (
              <option key={t.v} value={t.v}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="muted">
        {mode === "catchup" && "Slots lots of players have and you don't, quickest first."}
        {mode === "rare" && "Slots few players have, quickest first at your rates. Good for showing off."}
        {mode === "unknown" && "The wiki has no figure for these yet, mostly because they're new."}{" "}
        Times are averages, so expect to be lucky or dry.
      </p>
      {slots.isLoading && <p>Loading...</p>}
      {slots.isError && <p className="error">{slots.error.message}</p>}
      {slots.data && rows.length === 0 && <p className="empty">Nothing matches. Try a wider percentage or more time.</p>}
      <ul className="list chase">
        {rows.slice(0, MAX_ROWS).map((r) => (
          <li key={r.item_id}>
            <ItemIcon id={r.item_id} size={36} />
            <div className="grow">
              <OpenLink slot={r.item_id}>{r.name}</OpenLink>
              <div className="muted">
                <OpenLink activity={r.activities[0]} className="quiet">
                  {r.activities[0]}
                </OpenLink>
                {r.price !== null && r.price >= 100_000 && ` · worth ${gp(r.price)}`}
              </div>
            </div>
            <span className="time">{friendlyHours(r.hours)}</span>
            <Rarity pct={r.completion_pct} />
            <PinButton
              on={r.goal}
              name={r.name}
              onToggle={() => setGoal.mutate({ kind: "slot", ref: r.item_id, on: !r.goal })}
            />
          </li>
        ))}
      </ul>
      {rows.length > MAX_ROWS && (
        <p className="muted">
          Showing the quickest {MAX_ROWS} of {rows.length}.
        </p>
      )}
    </section>
  );
}
