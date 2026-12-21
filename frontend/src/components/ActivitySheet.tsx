import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useSetGoal, useSetHidden } from "../api/hooks";
import { keys } from "../api/keys";
import type { ActivityDetail, ActivityResult, ItemDetail } from "../api/types";
import { formatChance, formatHours, isFixed } from "../lib/format";
import { friendlyHours, gp } from "../lib/friendly";
import { Sheet } from "./Sheet";
import { ItemIcon, Meter, OpenLink, PinButton, Rarity, WikiLink } from "./ui";

function Summary({ r }: { r: ActivityResult }) {
  return (
    <>
      <h2 className="sheet-title">{r.name}</h2>
      <Meter have={r.slots_total - r.slots_left} total={r.slots_total} />
      <p className="lead">
        {r.done ? (
          "Every slot here is done."
        ) : (
          <>
            Next slot in about <strong>{friendlyHours(r.time_next_hours)}</strong>
            {r.fastest_slot && <>, most likely {r.fastest_slot}</>}
          </>
        )}
      </p>
      {r.blocked.length > 0 && <p className="notice">You still need: {r.blocked.join(", ")}</p>}
      <p className="tags">
        {r.tags.map((t) => (
          <span key={t} className="tag">
            {t}
          </span>
        ))}
      </p>
    </>
  );
}

/** Without an RSN there is no per-item detail to load. */
export function BrowseActivitySheet({ row, onClose }: { row: ActivityResult; onClose: () => void }) {
  return (
    <Sheet label={row.name} onClose={onClose}>
      <Summary r={row} />
      <p className="muted">Open an RSN to see each item and set your own rates.</p>
    </Sheet>
  );
}

export function ActivitySheet({ rsn, name, onClose }: { rsn: string; name: string; onClose: () => void }) {
  const detail = useQuery({ queryKey: keys.detail(rsn, name), queryFn: () => api.activityDetail(rsn, name) });
  const setGoal = useSetGoal(rsn);
  const setHidden = useSetHidden(rsn);
  const d = detail.data;
  return (
    <Sheet label={name} onClose={onClose}>
      {detail.isLoading && <p>Loading...</p>}
      {detail.isError && <p className="error">{detail.error.message}</p>}
      {d && (
        <>
          <Summary r={d.result} />
          <div className="row">
            <button
              type="button"
              className={d.result.goal ? "on" : "ghost"}
              aria-pressed={d.result.goal}
              onClick={() => setGoal.mutate({ kind: "activity", ref: name, on: !d.result.goal })}
            >
              {d.result.goal ? "★ Pinned" : "☆ Pin as a goal"}
            </button>
            <button
              type="button"
              className="ghost"
              onClick={() => setHidden.mutate({ name, on: !d.result.hidden })}
            >
              {d.result.hidden ? "Suggest this again" : "Not interested"}
            </button>
          </div>
          {d.notes && <p className="muted">{d.notes}</p>}
          <ul className="items">
            {d.items.map((it) => (
              // the sheet lists some items twice in one activity, once per way of getting them
              <Item key={`${it.item_id}-${it.category}-${it.k}`} rsn={rsn} activity={name} it={it} />
            ))}
          </ul>
          <RateForm rsn={rsn} name={name} d={d} />
        </>
      )}
    </Sheet>
  );
}

function Item({ rsn, activity, it }: { rsn: string; activity: string; it: ItemDetail }) {
  const setGoal = useSetGoal(rsn);
  const owned = it.state === "completed";
  return (
    <li className={`item ${it.state}`}>
      <ItemIcon id={it.item_id} />
      <div className="item-main">
        <OpenLink slot={it.item_id} className="item-name">
          {it.name}
        </OpenLink>
        <div className="item-sub">
          {owned ? <span className="ok">✓ Done</span> : <span>{formatChance(it.category, it.k)}</span>}
          {it.state === "locked" && <span>needs the one above first</span>}
          {it.price !== null && <span>worth {gp(it.price)}</span>}
          <WikiLink id={it.item_id} />
        </div>
        {!owned && isFixed(it.category, it.k) && it.k > 1 && (
          <Progress rsn={rsn} activity={activity} it={it} />
        )}
      </div>
      <Rarity pct={it.completion_pct} />
      {!owned && (
        <PinButton
          on={it.goal}
          name={it.name}
          onToggle={() => setGoal.mutate({ kind: "slot", ref: it.item_id, on: !it.goal })}
        />
      )}
    </li>
  );
}

function Progress({ rsn, activity, it }: { rsn: string; activity: string; it: ItemDetail }) {
  const qc = useQueryClient();
  const server = it.done_towards > 0 ? String(it.done_towards) : "";
  const [value, setValue] = useState(server);
  useEffect(() => setValue(server), [server]);
  const save = useMutation({
    mutationFn: (done: number | null) => api.setProgress(rsn, activity, it.item_id, done),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) }),
  });
  const commit = () => {
    if (value === server) return;
    const n = value.trim() === "" ? null : Number(value);
    if (n !== null && !(n >= 0)) return setValue(server);
    save.mutate(n);
  };
  return (
    <label className="progress-in">
      Done so far{" "}
      <input
        className="num"
        type="number"
        min={0}
        step="any"
        value={value}
        placeholder="0"
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && commit()}
      />{" "}
      of {it.k.toLocaleString("en")}
      {it.done_towards > 0 && !it.done_is_manual && <span className="muted"> (from Temple)</span>}
      {save.isError && <span className="error"> {save.error.message}</span>}
    </label>
  );
}

function RateForm({ rsn, name, d }: { rsn: string; name: string; d: ActivityDetail }) {
  const qc = useQueryClient();
  const [cph, setCph] = useState("");
  const [extra, setExtra] = useState("");
  // Seed from the server; a later refetch only re-seeds while there are no unsaved edits, or right
  // after a save / reset.
  const seeded = useRef<{ cph: string; extra: string } | null>(null);
  const forceSeed = useRef(false);
  useEffect(() => {
    const next = {
      cph: d.result.cph === null ? "" : String(d.result.cph),
      extra: String(d.result.extra_hours),
    };
    const prev = seeded.current;
    if (prev === null || forceSeed.current || (cph === prev.cph && extra === prev.extra)) {
      setCph(next.cph);
      setExtra(next.extra);
      forceSeed.current = false;
    }
    seeded.current = next;
  }, [d]);

  const onSuccess = () => {
    forceSeed.current = true;
    return qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) });
  };
  const save = useMutation({
    mutationFn: () => {
      const c = cph.trim() === "" ? null : Number(cph);
      const e = extra.trim() === "" ? null : Number(extra);
      // Only send values that differ from the sheet defaults, so unchanged fields stay uncustomised.
      return api.setRate(rsn, name, {
        cph: c !== null && c !== d.default_cph ? c : null,
        extra_hours: e !== null && e !== d.default_extra_hours ? e : null,
      });
    },
    onSuccess,
  });
  const reset = useMutation({ mutationFn: () => api.clearRate(rsn, name), onSuccess });
  const custom = d.result.cph_is_custom || d.result.extra_is_custom;
  const invalid =
    (cph.trim() !== "" && !(Number(cph) >= 0)) || (extra.trim() !== "" && !(Number(extra) >= 0));

  return (
    <details className="rates" open={custom}>
      <summary>
        Your rate: {d.result.cph ?? "none"} an hour {custom && <span className="tag">custom</span>}
      </summary>
      <form
        className="rate-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label>
          Completions an hour
          <input
            type="number"
            min={0}
            step="any"
            value={cph}
            onChange={(e) => setCph(e.target.value)}
            placeholder={d.default_cph === null ? "none" : String(d.default_cph)}
          />
        </label>
        <label>
          Setup time (hours)
          <input type="number" min={0} step="any" value={extra} onChange={(e) => setExtra(e.target.value)} />
        </label>
        <div className="row">
          <button type="submit" disabled={save.isPending || invalid}>
            Save
          </button>
          {custom && (
            <button type="button" className="ghost" disabled={reset.isPending} onClick={() => reset.mutate()}>
              Back to the sheet's rate
            </button>
          )}
        </div>
        {save.isError && <p className="error">{save.error.message}</p>}
        {reset.isError && <p className="error">{reset.error.message}</p>}
      </form>
      <p className="muted">
        The Log Adviser sheet's own method gives {formatHours(d.result.time_next_sheet_hours, d.result.done)}.
      </p>
    </details>
  );
}
