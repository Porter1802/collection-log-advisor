import { useMemo } from "react";
import { useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, isNoDatasetError } from "../api/client";
import { useSlots } from "../api/hooks";
import { keys } from "../api/keys";
import type { Drops } from "../api/types";
import { DifficultyBars } from "../components/DifficultyBars";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { ItemIcon, OpenLink, Rarity, Ring } from "../components/ui";
import { formatPct } from "../lib/format";

const monthName = (m: string, long = false) =>
  new Date(`${m}-15T00:00:00Z`).toLocaleDateString("en", long ? { month: "long", year: "numeric" } : { month: "short" });

function Months({ months }: { months: Drops["months"] }) {
  const max = Math.max(1, ...months.map((m) => m.count));
  return (
    <ol className="months">
      {months.map((m) => (
        <li key={m.month} tabIndex={0} aria-label={`${monthName(m.month, true)}: ${m.count} new slots`}>
          <span className="tip">
            {monthName(m.month, true)}: {m.count}
          </span>
          <span className="col-area">
            {m.count > 0 && <span className="col-value">{m.count}</span>}
            <span className="col-bar" style={{ height: `${(m.count / max) * 100}%` }} />
          </span>
          <span className="col-label">{monthName(m.month)}</span>
        </li>
      ))}
    </ol>
  );
}

export default function Stats() {
  const { rsn = "" } = useParams();
  const query = useQuery({ queryKey: keys.stats(rsn), queryFn: () => api.stats(rsn) });
  const drops = useQuery({ queryKey: keys.drops(rsn), queryFn: () => api.drops(rsn) });
  const slots = useSlots(rsn);

  const closest = useMemo(() => {
    const m = new Map<string, { have: number; total: number }>();
    for (const r of slots.data ?? []) {
      for (const t of r.tabs) {
        const e = m.get(t) ?? { have: 0, total: 0 };
        e.total += 1;
        if (r.completed) e.have += 1;
        m.set(t, e);
      }
    }
    return [...m]
      .filter(([, v]) => v.have > 0 && v.have < v.total)
      .sort(([, a], [, b]) => b.have / b.total - a.have / a.total)
      .slice(0, 10)
      .map(([label, v]) => ({ label, completed: v.have, count: v.total }));
  }, [slots.data]);

  if (query.isError && isNoDatasetError(query.error)) return <NoDatasetNotice />;
  const s = query.data;
  const pct = s && s.total > 0 ? s.completed / s.total : 0;
  const d = drops.data;

  return (
    <section>
      <h1>Progress</h1>
      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {s && (
        <div className="overall-row">
          <Ring fraction={pct} size={128}>
            {formatPct(pct)}
          </Ring>
          <div>
            <h2 className="overall">
              {s.completed.toLocaleString("en")} / {s.total.toLocaleString("en")}
            </h2>
            <p className="muted">slots in your log, {(s.total - s.completed).toLocaleString("en")} to go</p>
            {d && d.tracked_since && (
              <p>
                <strong>{d.week}</strong> new this week, <strong>{d.month}</strong> in the last 30 days,{" "}
                <strong>{d.year}</strong> in the last year
              </p>
            )}
          </div>
        </div>
      )}
      {d && d.tracked_since && (
        <section className="panel">
          <h2>New slots by month</h2>
          <Months months={d.months} />
          <p className="muted">
            Temple started tracking this log on {new Date(d.tracked_since).toLocaleDateString()}. Slots from before
            then have no real date, so they aren't counted here.
          </p>
        </section>
      )}
      <div className="columns two">
        {closest.length > 0 && <DifficultyBars title="Closest sections to finishing" bars={closest} />}
        {s && (
          <DifficultyBars
            title="By difficulty (1 is easiest)"
            bars={s.by_difficulty.map((x) => ({
              label: String(x.difficulty),
              completed: x.completed,
              count: x.count,
            }))}
          />
        )}
      </div>
      {d && d.recent.length > 0 && (
        <section className="panel">
          <h2>Recent drops</h2>
          <ul className="list timeline">
            {d.recent.slice(0, 24).map((r) => (
              <li key={r.item_id}>
                <ItemIcon id={r.item_id} />
                <div className="grow">
                  <OpenLink slot={r.item_id}>{r.name}</OpenLink>
                  <div className="muted">{new Date(r.at).toLocaleDateString()}</div>
                </div>
                <Rarity pct={r.completion_pct} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
