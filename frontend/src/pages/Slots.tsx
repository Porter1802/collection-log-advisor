import { useMemo, useState } from "react";
import { useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isNoDatasetError } from "../api/client";
import { keys } from "../api/keys";
import type { SlotRow } from "../api/types";
import { SyncBar } from "../components/SyncBar";
import { NoDatasetNotice } from "../components/NoDatasetNotice";

export default function Slots() {
  const { rsn = "" } = useParams();
  const qc = useQueryClient();
  const query = useQuery({ queryKey: keys.slots(rsn), queryFn: () => api.slots(rsn) });

  const [search, setSearch] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [completed, setCompleted] = useState<"all" | "yes" | "no">("all");

  const toggle = useMutation({
    mutationFn: ({ itemId, on }: { itemId: number; on: boolean }) =>
      on ? api.setItemOverride(rsn, itemId) : api.clearItemOverride(rsn, itemId),
    onMutate: async ({ itemId, on }) => {
      await qc.cancelQueries({ queryKey: keys.slots(rsn) });
      const prev = qc.getQueryData<SlotRow[]>(keys.slots(rsn));
      qc.setQueryData<SlotRow[]>(keys.slots(rsn), (rows) =>
        rows?.map((r) => (r.item_id === itemId ? { ...r, overridden: on } : r)),
      );
      return { prev };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(keys.slots(rsn), ctx.prev);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) }),
  });

  const difficulties = useMemo(
    () => [...new Set((query.data ?? []).map((r) => r.difficulty))].sort((a, b) => a - b),
    [query.data],
  );

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (query.data ?? []).filter((r) => {
      if (q && !r.name.toLowerCase().includes(q)) return false;
      if (difficulty !== "" && r.difficulty !== Number(difficulty)) return false;
      if (completed === "yes" && !r.completed) return false;
      if (completed === "no" && r.completed) return false;
      return true;
    });
  }, [query.data, search, difficulty, completed]);

  if (query.isError && isNoDatasetError(query.error)) {
    return (
      <section>
        <SyncBar rsn={rsn} />
        <NoDatasetNotice />
      </section>
    );
  }

  return (
    <section>
      <SyncBar rsn={rsn} />
      <div className="filters">
        <input
          type="search"
          placeholder="Search slots"
          aria-label="Search slots"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label>
          Difficulty{" "}
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="">All</option>
            {difficulties.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
        <label>
          Completed{" "}
          <select value={completed} onChange={(e) => setCompleted(e.target.value as "all" | "yes" | "no")}>
            <option value="all">All</option>
            <option value="yes">Yes</option>
            <option value="no">No</option>
          </select>
        </label>
      </div>
      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {toggle.isError && <p className="error">{toggle.error.message}</p>}
      {query.data && (
        <>
          <p className="muted">
            {rows.length} of {query.data.length} slots
          </p>
          <div className="table-scroll">
          <table className="activities slots">
            <thead>
              <tr>
                <th>Slot</th>
                <th>Difficulty</th>
                <th>Completed</th>
                <th>Source</th>
                <th>Override</th>
                <th>Activity count</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.item_id} className={r.completed ? "done" : undefined}>
                  <td>{r.name}</td>
                  <td>{r.difficulty}</td>
                  <td>{r.completed ? "Yes" : "No"}</td>
                  <td>{r.source ?? "—"}</td>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Override ${r.name}`}
                      checked={r.overridden}
                      onChange={(e) => toggle.mutate({ itemId: r.item_id, on: e.target.checked })}
                    />
                  </td>
                  <td>{r.activity_count}</td>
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
