import { useMemo } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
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
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { ItemIcon, Meter, OpenLink } from "../components/ui";
import { formatHours } from "../lib/format";
import { friendlyHours } from "../lib/friendly";
import { sortRows } from "../lib/sortActivities";
import { useStored } from "../lib/stored";
import { cycleTag, matchesTags, type TagState } from "../lib/tagFilter";

const col = createColumnHelper<ActivityResult>();

/** Value used for sorting each column id. Time columns also push done rows last. */
const SORT_VALUE: Record<string, (r: ActivityResult) => number | string | null> = {
  name: (r) => r.name.toLowerCase(),
  time: (r) => r.time_next_hours,
  sheet: (r) => r.time_next_sheet_hours,
  easiest: (r) => r.easiest_slot,
  difficulty: (r) => r.difficulty,
  progress: (r) => r.pct_complete,
  tags: (r) => r.tags.join(","),
};
const DONE_LAST = new Set(["time", "sheet"]);
const WIDE = new Set(["difficulty", "easiest", "tags"]); // dropped on phones; the sheet has them

const columns = [
  col.accessor("name", {
    id: "name",
    header: "Activity",
    cell: ({ row: { original: r } }) => (
      <div className="cell-activity">
        {r.fastest_item_id !== null ? <ItemIcon id={r.fastest_item_id} /> : <span className="icon" />}
        <div>
          <OpenLink activity={r.name} onClick={(e) => e.stopPropagation()}>
            {r.name}
          </OpenLink>
          {r.goal && <span title="Pinned as a goal"> ★</span>}
          <div className="muted">
            {r.blocked.length > 0 ? `Needs ${r.blocked.join(", ")}` : r.fastest_slot && `Next: ${r.fastest_slot}`}
          </div>
        </div>
      </div>
    ),
  }),
  col.accessor("time_next_hours", {
    id: "time",
    header: "Next slot in",
    cell: (c) => (c.row.original.done ? "Done" : friendlyHours(c.getValue())),
  }),
  col.accessor("time_next_sheet_hours", {
    id: "sheet",
    header: "Sheet method",
    cell: (c) => formatHours(c.getValue(), c.row.original.done),
    meta: { muted: true },
  }),
  col.accessor("pct_complete", {
    id: "progress",
    header: "Slots",
    cell: ({ row: { original: r } }) => <Meter have={r.slots_total - r.slots_left} total={r.slots_total} />,
  }),
  col.accessor("difficulty", {
    id: "difficulty",
    header: "Difficulty",
    cell: (c) => c.getValue() ?? "",
  }),
  col.accessor("easiest_slot", { id: "easiest", header: "Easiest slot", cell: (c) => c.getValue() ?? "" }),
  col.display({
    id: "tags",
    header: "Tags",
    cell: (c) => <span className="muted">{c.row.original.tags.join(", ")}</span>,
  }),
];

export default function Activities() {
  const { rsn } = useParams();
  const browse = rsn === undefined;
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const browseIronman = params.get("ironman") === "true";

  const query = useQuery({
    queryKey: browse ? keys.browse(browseIronman) : keys.activities(rsn),
    queryFn: () => (browse ? api.browseActivities(browseIronman) : api.activities(rsn)),
  });

  const [sorting, setSorting] = useStored<SortingState>("cla:act:sort", [{ id: "time", desc: false }]);
  const [tagList, setTagList] = useStored<[string, "include" | "exclude"][]>("cla:act:tags", []);
  const [search, setSearch] = useStored("cla:act:search", "");
  const [minDiff, setMinDiff] = useStored("cla:act:min", "");
  const [maxDiff, setMaxDiff] = useStored("cla:act:max", "");
  const [showDone, setShowDone] = useStored("cla:act:done", false);
  const [showAll, setShowAll] = useStored("cla:act:all", false);
  const [showSheet, setShowSheet] = useStored("cla:act:sheet", false);
  const tags: TagState = useMemo(() => new Map(tagList), [tagList]);

  const allTags = useMemo(
    () => [...new Set((query.data ?? []).flatMap((r) => r.tags))].sort(),
    [query.data],
  );

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const lo = minDiff === "" ? -Infinity : Number(minDiff);
    const hi = maxDiff === "" ? Infinity : Number(maxDiff);
    const filtered = (query.data ?? []).filter((r) => {
      if (!showDone && r.done) return false;
      if (!showAll && (r.hidden || r.blocked.length > 0)) return false;
      if (q && !`${r.name} ${r.fastest_slot ?? ""}`.toLowerCase().includes(q)) return false;
      if (!matchesTags(r.tags, tags)) return false;
      if (minDiff !== "" || maxDiff !== "") {
        if (r.difficulty === null || r.difficulty < lo || r.difficulty > hi) return false;
      }
      return true;
    });
    const s = sorting[0];
    if (!s) return filtered;
    return sortRows(filtered, SORT_VALUE[s.id] ?? SORT_VALUE.time, s.desc, DONE_LAST.has(s.id));
  }, [query.data, search, minDiff, maxDiff, showDone, showAll, tags, sorting]);

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting, columnVisibility: { sheet: showSheet, easiest: showSheet } },
    manualSorting: true,
    enableSortingRemoval: false,
    getCoreRowModel: getCoreRowModel(),
    getRowId: (r) => r.name,
  });

  const filterCount =
    tagList.length +
    [minDiff !== "" || maxDiff !== "", showDone, showAll, showSheet].filter(Boolean).length;
  const filtersOn = search !== "" || filterCount > 0;
  const open = (name: string) => {
    const next = new URLSearchParams(params);
    next.set("activity", name);
    navigate({ search: next.toString() }, { preventScrollReset: true });
  };
  const toggleIronman = (v: boolean) => {
    const next = new URLSearchParams(params);
    if (v) next.set("ironman", "true");
    else next.delete("ironman");
    setParams(next);
  };

  if (query.isError && isNoDatasetError(query.error)) return <NoDatasetNotice />;

  const cellClass = (id: string, muted?: boolean) =>
    [`c-${id}`, muted && "muted", WIDE.has(id) && "wide"].filter(Boolean).join(" ");

  return (
    <section>
      <h1>Activities</h1>
      {browse && (
        <div className="syncbar">
          <span className="muted">Browsing without an RSN, so every slot counts as missing.</span>
          <label className="check">
            <input type="checkbox" checked={browseIronman} onChange={(e) => toggleIronman(e.target.checked)} />{" "}
            Ironman
          </label>
        </div>
      )}

      <div className="filters">
        <input
          type="search"
          placeholder="Search activities or next slots"
          aria-label="Search activities"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <details className="menu">
          <summary>Filters{filterCount > 0 && ` (${filterCount})`}</summary>
          <div className="menu-panel">
            <div className="chips">
              {allTags.map((t) => {
                const mode = tags.get(t);
                const word = mode === "include" ? "only" : mode === "exclude" ? "not" : "";
                return (
                  <button
                    key={t}
                    type="button"
                    className={`chip ${mode ?? "off"}`}
                    aria-pressed={mode !== undefined}
                    title="Click to change: only these, not these, off"
                    onClick={() => setTagList([...cycleTag(tags, t)])}
                  >
                    {word} {t}
                  </button>
                );
              })}
            </div>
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
            {" to "}
            <input
              className="num"
              type="number"
              aria-label="Maximum difficulty"
              placeholder="max"
              value={maxDiff}
              onChange={(e) => setMaxDiff(e.target.value)}
            />
          </label>
          <label className="check">
            <input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} /> Show done
          </label>
          {!browse && (
            <label className="check">
              <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> Show hidden
              and not possible yet
            </label>
          )}
          <label className="check">
            <input type="checkbox" checked={showSheet} onChange={(e) => setShowSheet(e.target.checked)} /> Sheet
            columns
          </label>
          </div>
        </details>
        {filtersOn && (
          <button
            type="button"
            className="ghost"
            onClick={() => {
              setSearch("");
              setTagList([]);
              setMinDiff("");
              setMaxDiff("");
              setShowDone(false);
              setShowAll(false);
              setShowSheet(false);
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {query.data && (
        <>
          <p className="muted">
            {rows.length} of {query.data.length} activities
          </p>
          <div className="table-scroll">
            <table className="activities">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((h) => {
                      const dir = h.column.getIsSorted();
                      return (
                        <th
                          key={h.id}
                          className={cellClass(h.column.id, h.column.columnDef.meta?.muted)}
                          aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"}
                        >
                          <button
                            type="button"
                            className="th-btn"
                            onClick={() => setSorting([{ id: h.column.id, desc: dir === "asc" }])}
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
                    className={r.original.done || r.original.blocked.length || r.original.hidden ? "dim" : undefined}
                    onClick={() => open(r.original.name)}
                  >
                    {r.getVisibleCells().map((c) => (
                      <td key={c.id} className={cellClass(c.column.id, c.column.columnDef.meta?.muted)}>
                        {flexRender(c.column.columnDef.cell, c.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
