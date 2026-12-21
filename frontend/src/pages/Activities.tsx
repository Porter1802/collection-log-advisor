import { useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { api, isNoDatasetError } from "../api/client";
import { keys } from "../api/keys";
import type { ActivityResult } from "../api/types";
import { SyncBar } from "../components/SyncBar";
import { ActivityDrawer } from "../components/ActivityDrawer";
import { formatHours } from "../lib/format";
import { cycleTag, matchesTags, type TagState } from "../lib/tagFilter";
import { sortRows } from "../lib/sortActivities";

const col = createColumnHelper<ActivityResult>();

/** Value used for sorting each column id. Time columns also push done rows last. */
const SORT_VALUE: Record<string, (r: ActivityResult) => number | string | null> = {
  name: (r) => r.name.toLowerCase(),
  time: (r) => r.time_next_hours,
  sheet: (r) => r.time_next_sheet_hours,
  fastest: (r) => r.fastest_slot,
  easiest: (r) => r.easiest_slot,
  difficulty: (r) => r.difficulty,
  slots: (r) => r.slots_left,
  pct: (r) => r.pct_complete,
  tags: (r) => r.tags.join(","),
};
const DONE_LAST = new Set(["time", "sheet"]);

const columns = [
  col.accessor("name", { id: "name", header: "Activity" }),
  col.accessor("time_next_hours", {
    id: "time",
    header: "Time to next slot",
    cell: (c) => formatHours(c.getValue(), c.row.original.done),
  }),
  col.accessor("time_next_sheet_hours", {
    id: "sheet",
    header: "Sheet method",
    cell: (c) => formatHours(c.getValue(), c.row.original.done),
    meta: { muted: true },
  }),
  col.accessor("fastest_slot", { id: "fastest", header: "Fastest slot", cell: (c) => c.getValue() ?? "—" }),
  col.accessor("easiest_slot", { id: "easiest", header: "Easiest slot", cell: (c) => c.getValue() ?? "—" }),
  col.accessor("difficulty", {
    id: "difficulty",
    header: "Difficulty",
    cell: (c) => (c.getValue() === null ? "—" : c.getValue()),
  }),
  col.display({
    id: "slots",
    header: "Slots",
    cell: (c) => `${c.row.original.slots_left}/${c.row.original.slots_total}`,
  }),
  col.accessor("pct_complete", {
    id: "pct",
    header: "% complete",
    cell: (c) => `${c.getValue().toFixed(1)}%`,
  }),
  col.display({ id: "tags", header: "Tags", cell: (c) => c.row.original.tags.join(", ") }),
];

export default function Activities() {
  const { rsn } = useParams();
  const browse = rsn === undefined;
  const [params, setParams] = useSearchParams();
  const browseIronman = params.get("ironman") === "true";

  const query = useQuery({
    queryKey: browse ? keys.browse(browseIronman) : keys.activities(rsn),
    queryFn: () => (browse ? api.browseActivities(browseIronman) : api.activities(rsn)),
  });

  const [sorting, setSorting] = useState<SortingState>([{ id: "time", desc: false }]);
  const [tags, setTags] = useState<TagState>(new Map());
  const [search, setSearch] = useState("");
  const [minDiff, setMinDiff] = useState("");
  const [maxDiff, setMaxDiff] = useState("");
  const [hideDone, setHideDone] = useState(false);
  const [showSheet, setShowSheet] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);

  const allTags = useMemo(
    () => [...new Set((query.data ?? []).flatMap((r) => r.tags))].sort(),
    [query.data],
  );

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const lo = minDiff === "" ? -Infinity : Number(minDiff);
    const hi = maxDiff === "" ? Infinity : Number(maxDiff);
    const filtered = (query.data ?? []).filter((r) => {
      if (hideDone && r.done) return false;
      if (q && !r.name.toLowerCase().includes(q)) return false;
      if (!matchesTags(r.tags, tags)) return false;
      if (minDiff !== "" || maxDiff !== "") {
        if (r.difficulty === null || r.difficulty < lo || r.difficulty > hi) return false;
      }
      return true;
    });
    const s = sorting[0];
    if (!s) return filtered;
    const value = SORT_VALUE[s.id] ?? SORT_VALUE.time;
    return sortRows(filtered, value, s.desc, DONE_LAST.has(s.id));
  }, [query.data, search, minDiff, maxDiff, hideDone, tags, sorting]);

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting, columnVisibility: { sheet: showSheet } },
    onSortingChange: setSorting,
    manualSorting: true,
    enableSortingRemoval: false,
    getCoreRowModel: getCoreRowModel(),
    getRowId: (r) => r.name,
  });

  const selectedRow = selected ? (query.data ?? []).find((r) => r.name === selected) : undefined;

  const toggleIronman = (v: boolean) => {
    const next = new URLSearchParams(params);
    if (v) next.set("ironman", "true");
    else next.delete("ironman");
    setParams(next);
  };

  if (query.isError && isNoDatasetError(query.error)) {
    return (
      <section>
        {!browse && <SyncBar rsn={rsn} />}
        <p className="empty">
          No sheet data has been loaded yet, so activities cannot be calculated. The first import
          may still be running, or Google could not be reached. Check back shortly.
        </p>
      </section>
    );
  }

  return (
    <section>
      {browse ? (
        <div className="syncbar">
          <span className="muted">Browsing without an RSN: all slots outstanding.</span>
          <label className="toggle">
            <input
              type="checkbox"
              checked={browseIronman}
              onChange={(e) => toggleIronman(e.target.checked)}
            />{" "}
            Ironman
          </label>
        </div>
      ) : (
        <SyncBar rsn={rsn} />
      )}

      <div className="filters">
        <input
          type="search"
          placeholder="Search activities"
          aria-label="Search activities"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label>
          Difficulty{" "}
          <input
            className="num"
            type="number"
            aria-label="Minimum difficulty"
            placeholder="min"
            value={minDiff}
            onChange={(e) => setMinDiff(e.target.value)}
          />
          {"–"}
          <input
            className="num"
            type="number"
            aria-label="Maximum difficulty"
            placeholder="max"
            value={maxDiff}
            onChange={(e) => setMaxDiff(e.target.value)}
          />
        </label>
        <label>
          <input type="checkbox" checked={hideDone} onChange={(e) => setHideDone(e.target.checked)} />{" "}
          Hide done
        </label>
        <label>
          <input type="checkbox" checked={showSheet} onChange={(e) => setShowSheet(e.target.checked)} />{" "}
          Sheet method column
        </label>
      </div>
      <div className="chips">
        {allTags.map((t) => {
          const mode = tags.get(t);
          return (
            <button
              key={t}
              type="button"
              className={`chip ${mode ?? "off"}`}
              aria-pressed={mode !== undefined}
              title="Click to cycle include / exclude / off"
              onClick={() => setTags((s) => cycleTag(s, t))}
            >
              {mode === "exclude" ? "−" : mode === "include" ? "+" : ""} {t}
            </button>
          );
        })}
      </div>

      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {query.data && (
        <>
          <p className="muted">
            {rows.length} of {query.data.length} activities
          </p>
          <div className="with-drawer">
            <table className="activities">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((h) => {
                      const dir = h.column.getIsSorted();
                      return (
                        <th
                          key={h.id}
                          className={h.column.columnDef.meta?.muted ? "muted" : undefined}
                          aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"}
                        >
                          <button
                            type="button"
                            className="th-btn"
                            onClick={() =>
                              setSorting([{ id: h.column.id, desc: dir === "asc" }])
                            }
                          >
                            {flexRender(h.column.columnDef.header, h.getContext())}
                            {dir === "asc" ? " ▲" : dir === "desc" ? " ▼" : ""}
                          </button>
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((r) => (
                  <tr
                    key={r.id}
                    className={r.original.done ? "done" : undefined}
                    onClick={() => setSelected(r.original.name)}
                    data-selected={selected === r.original.name}
                  >
                    {r.getVisibleCells().map((c) => (
                      <td key={c.id} className={c.column.columnDef.meta?.muted ? "muted" : undefined}>
                        {flexRender(c.column.columnDef.cell, c.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {selectedRow && (
              <ActivityDrawer
                key={selectedRow.name}
                rsn={rsn}
                row={selectedRow}
                onClose={() => setSelected(null)}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}

