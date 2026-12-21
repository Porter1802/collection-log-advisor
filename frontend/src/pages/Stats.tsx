import { useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, isNoDatasetError } from "../api/client";
import { keys } from "../api/keys";
import { SyncBar } from "../components/SyncBar";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { formatPct } from "../lib/format";
import { DifficultyBars } from "../components/DifficultyBars";

export default function Stats() {
  const { rsn = "" } = useParams();
  const query = useQuery({ queryKey: keys.stats(rsn), queryFn: () => api.stats(rsn) });

  if (query.isError && isNoDatasetError(query.error)) {
    return (
      <section>
        <SyncBar rsn={rsn} />
        <NoDatasetNotice />
      </section>
    );
  }
  const s = query.data;
  const pct = s && s.total > 0 ? s.completed / s.total : 0;

  return (
    <section>
      <SyncBar rsn={rsn} />
      {query.isLoading && <p>Loading...</p>}
      {query.isError && <p className="error">{query.error.message}</p>}
      {s && (
        <>
          <h2 className="overall">
            {s.completed} / {s.total} ({formatPct(pct)})
          </h2>
          <div className="bars-grid">
            <DifficultyBars
              title="By difficulty"
              bars={s.by_difficulty.map((d) => ({
                label: String(d.difficulty),
                completed: d.completed,
                count: d.count,
              }))}
            />
            <DifficultyBars
              title="Cumulative"
              bars={s.by_difficulty.map((d) => ({
                label: d.difficulty === 1 ? "1" : `1 - ${d.difficulty}`,
                completed: d.cum_completed,
                count: d.cum_count,
              }))}
            />
          </div>
        </>
      )}
    </section>
  );
}
