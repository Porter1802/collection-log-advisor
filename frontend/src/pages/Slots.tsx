import { useMemo } from "react";
import { useParams } from "react-router";
import { isNoDatasetError } from "../api/client";
import { useSetOwned, useSlots } from "../api/hooks";
import type { SlotRow } from "../api/types";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { ItemIcon, OpenLink, Rarity } from "../components/ui";
import { friendlyHours } from "../lib/friendly";
import { useStored } from "../lib/stored";

const ALL = "";

export default function Slots() {
  const { rsn = "" } = useParams();
  const query = useSlots(rsn);
  const setOwned = useSetOwned(rsn);
  const [tab, setTab] = useStored("cla:log:tab", ALL);
  const [view, setView] = useStored<"grid" | "table">("cla:log:view", "grid");
  const [search, setSearch] = useStored("cla:log:search", "");
  const [owned, setOwnedFilter] = useStored<"all" | "yes" | "no">("cla:log:owned", "all");

  const sections = useMemo(() => {
    const m = new Map<string, { have: number; total: number }>();
    for (const r of query.data ?? []) {
      for (const t of r.tabs.length ? r.tabs : ["Other"]) {
        const e = m.get(t) ?? { have: 0, total: 0 };
        e.total += 1;
        if (r.completed) e.have += 1;
        m.set(t, e);
      }
    }
    return [...m].map(([name, v]) => ({ name, ...v })).sort((a, b) => a.name.localeCompare(b.name));
  }, [query.data]);
  const active = sections.some((s) => s.name === tab) ? tab : ALL;

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (query.data ?? []).filter((r) => {
      if (q && !r.name.toLowerCase().includes(q)) return false;
      if (!q && active !== ALL && !(r.tabs.length ? r.tabs : ["Other"]).includes(active)) return false;
      if (owned === "yes" && !r.completed) return false;
      if (owned === "no" && r.completed) return false;
      return true;
    });
  }, [query.data, search, active, owned]);

  if (query.isError && isNoDatasetError(query.error)) return <NoDatasetNotice />;
  const all = query.data ?? [];
  const totalHave = all.filter((r) => r.completed).length;

  return (
    <section>
      <h1>Collection log</h1>
      <div className="filters">
        <input
          type="search"
          placeholder="Search every slot"
          aria-label="Search slots"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label className="only-phone">
          Section{" "}
          <select value={active} onChange={(e) => setTab(e.target.value)}>
            <option value={ALL}>Everything</option>
            {sections.map((s) => (
              <option key={s.name} value={s.name}>
                {s.name} ({s.have}/{s.total})
              </option>
            ))}
          </select>
        </label>
        <label>
          Show{" "}
          <select value={owned} onChange={(e) => setOwnedFilter(e.target.value as "all" | "yes" | "no")}>
            <option value="all">all slots</option>
            <option value="no">missing</option>
            <option value="yes">in my log</option>
          </select>
        </label>
        <div className="segmented small" role="group" aria-label="View">
          <button type="button" aria-pressed={view === "grid"} onClick={() => setView("grid")}>
            Icons
          </button>
          <button type="button" aria-pressed={view === "table"} onClick={() => setView("table")}>
            Table
          </button>
        </div>
      </div>
      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {setOwned.isError && <p className="error">{setOwned.error.message}</p>}
      {query.data && (
        <div className="log">
          <nav className="log-tabs" aria-label="Log sections">
            <SectionButton name="Everything" have={totalHave} total={all.length} on={active === ALL} go={() => setTab(ALL)} />
            {sections.map((s) => (
              <SectionButton key={s.name} {...s} on={active === s.name} go={() => setTab(s.name)} />
            ))}
          </nav>
          <div className="log-page">
            <h2>
              {search.trim() ? "Search results" : active === ALL ? "Everything" : active}{" "}
              <span className="muted">
                {rows.filter((r) => r.completed).length}/{rows.length}
              </span>
            </h2>
            {rows.length === 0 && <p className="muted">No slots match.</p>}
            {view === "grid" ? <Grid rows={rows} /> : <SlotTable rows={rows} onOwned={setOwned.mutate} />}
          </div>
        </div>
      )}
    </section>
  );
}

function SectionButton(p: { name: string; have: number; total: number; on: boolean; go: () => void }) {
  return (
    <button
      type="button"
      className={p.have >= p.total ? "full" : p.have === 0 ? "none" : ""}
      aria-current={p.on}
      onClick={p.go}
    >
      <span>{p.name}</span>
      <span>
        {p.have}/{p.total}
      </span>
    </button>
  );
}

function Grid({ rows }: { rows: SlotRow[] }) {
  return (
    <ul className="grid">
      {rows.map((r) => (
        <li key={r.item_id}>
          <OpenLink
            slot={r.item_id}
            className={r.completed ? "have" : "missing"}
            title={r.name}
            aria-label={`${r.name}, ${r.completed ? "in your log" : "missing"}`}
          >
            <ItemIcon id={r.item_id} size={36} />
            {r.goal && !r.completed && <span className="star">★</span>}
          </OpenLink>
        </li>
      ))}
    </ul>
  );
}

function SlotTable({
  rows,
  onOwned,
}: {
  rows: SlotRow[];
  onOwned: (v: { itemId: number; on: boolean }) => void;
}) {
  return (
    <div className="table-scroll">
      <table className="activities slots">
        <thead>
          <tr>
            <th>Slot</th>
            <th>Players</th>
            <th>Time</th>
            <th className="wide">Difficulty</th>
            <th className="wide">Best place</th>
            <th>I have this</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.item_id} className={r.completed ? "dim" : undefined}>
              <td>
                <div className="cell-activity">
                  <ItemIcon id={r.item_id} size={28} />
                  <OpenLink slot={r.item_id}>{r.name}</OpenLink>
                </div>
              </td>
              <td>
                <Rarity pct={r.completion_pct} />
              </td>
              <td>{r.completed ? "Done" : friendlyHours(r.hours)}</td>
              <td className="wide">{r.difficulty}</td>
              <td className="wide">
                {r.activities[0] && <OpenLink activity={r.activities[0]}>{r.activities[0]}</OpenLink>}
              </td>
              <td>
                {r.source === "temple" ? (
                  <span className="ok">✓ Temple</span>
                ) : (
                  <input
                    type="checkbox"
                    aria-label={`I have ${r.name}`}
                    checked={r.overridden}
                    onChange={(e) => onOwned({ itemId: r.item_id, on: e.target.checked })}
                  />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
