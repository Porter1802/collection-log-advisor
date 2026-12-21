import { useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isNoDatasetError } from "../api/client";
import { useSetHidden } from "../api/hooks";
import { keys } from "../api/keys";
import type { RateOverrideIn } from "../api/types";
import { NoDatasetNotice } from "../components/NoDatasetNotice";
import { RefreshButton } from "../components/RefreshButton";
import { relativeTime } from "../lib/relativeTime";

const show = (v: number | null) => (v === null ? "default" : String(v));

export default function Settings() {
  const { rsn = "" } = useParams();
  const qc = useQueryClient();
  const activities = useQuery({ queryKey: keys.activities(rsn), queryFn: () => api.activities(rsn) });
  const slots = useQuery({ queryKey: keys.slots(rsn), queryFn: () => api.slots(rsn) });
  const profile = useQuery({ queryKey: keys.profile(rsn), queryFn: () => api.profile(rsn) });
  const quests = useQuery({ queryKey: keys.quests(rsn), queryFn: () => api.quests(rsn) });
  const hidden = useQuery({ queryKey: keys.hidden(rsn), queryFn: () => api.hidden(rsn) });
  const reference = useQuery({ queryKey: keys.reference, queryFn: api.reference });
  const orphans = useQuery({ queryKey: keys.orphans(rsn), queryFn: () => api.orphans(rsn) });
  const dataset = useQuery({ queryKey: keys.dataset, queryFn: api.dataset });

  const onSuccess = () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) });
  const setHidden = useSetHidden(rsn);
  const setIronman = useMutation({ mutationFn: (v: boolean) => api.setSettings(rsn, v), onSuccess });
  const setQuests = useMutation({ mutationFn: (m: string[]) => api.setQuests(rsn, m), onSuccess });
  const clearRate = useMutation({ mutationFn: (name: string) => api.clearRate(rsn, name), onSuccess });
  const clearItem = useMutation({
    mutationFn: (id: number) => api.clearItemOverride(rsn, id),
    onSuccess,
  });
  const reassign = useMutation({
    mutationFn: async (v: { from: string; to: string; body: RateOverrideIn }) => {
      await api.setRate(rsn, v.to, v.body);
      await api.clearRate(rsn, v.from);
    },
    onSuccess,
  });

  const noDataset = [activities, slots, orphans].some((q) => q.isError && isNoDatasetError(q.error));
  if (noDataset) {
    return (
      <NoDatasetNotice />
    );
  }

  const customRates = (activities.data ?? []).filter((a) => a.cph_is_custom || a.extra_is_custom);
  const overrides = (slots.data ?? []).filter((s) => s.overridden);
  const names = (activities.data ?? []).map((a) => a.name);
  const err = [activities, slots, orphans].find((q) => q.isError)?.error;
  const mutErr = [clearRate, clearItem, reassign, setIronman, setQuests, setHidden].find((m) => m.isError)?.error;

  return (
    <section>
      <h1>Settings</h1>
      {err && <p className="error">{err.message}</p>}
      {mutErr && <p className="error">{mutErr.message}</p>}

      <h2>Account</h2>
      <label className="check">
        <input
          type="checkbox"
          checked={profile.data?.is_ironman ?? false}
          disabled={!profile.data || setIronman.isPending}
          onChange={(e) => setIronman.mutate(e.target.checked)}
        />{" "}
        Ironman (uses the sheet's ironman rates)
      </label>

      <h2>Quests you haven't done</h2>
      <p className="muted">
        I assume you've done every quest. Tick any you haven't and I'll stop suggesting what they unlock.
        Skill levels come from Temple.
      </p>
      <div className="checks">
        {quests.data?.quests.map((q) => {
          const missing = quests.data.missing.includes(q);
          return (
            <label key={q} className="check">
              <input
                type="checkbox"
                checked={missing}
                disabled={setQuests.isPending}
                onChange={() =>
                  setQuests.mutate(
                    missing ? quests.data.missing.filter((x) => x !== q) : [...quests.data.missing, q],
                  )
                }
              />{" "}
              {q}
            </label>
          );
        })}
      </div>

      <h2>Activities you're not interested in</h2>
      {hidden.data && hidden.data.hidden.length === 0 && <p className="muted">None hidden.</p>}
      <ul className="list">
        {hidden.data?.hidden.map((n) => (
          <li key={n}>
            <span className="grow">{n}</span>
            <button type="button" className="ghost" onClick={() => setHidden.mutate({ name: n, on: false })}>
              Suggest again
            </button>
          </li>
        ))}
      </ul>

      <h2>Data</h2>
      <p className="muted">
        {reference.data?.completion_updated_at
          ? `Wiki percentages for ${reference.data.completion_count.toLocaleString("en")} slots, last updated on the wiki ${new Date(reference.data.completion_updated_at).toLocaleDateString()}. Prices checked ${relativeTime(reference.data.prices_fetched_at)}.`
          : "No wiki percentages loaded yet."}
        {Object.entries(reference.data?.errors ?? {}).map(([k, v]) => (
          <span key={k} className="error">
            {" "}
            Latest {k} refresh failed: {v}.
          </span>
        ))}
      </p>
      <p className="muted">
        {dataset.data?.active
          ? `Log Adviser sheet ${dataset.data.version ?? "unknown"}, last checked ${relativeTime(dataset.data.fetched_at)}. `
          : "No sheet data loaded. "}
        The sheet is re-imported automatically every day.{" "}
        <RefreshButton label="Refresh sheet" />
      </p>

      <h2>Custom rates</h2>
      {customRates.length === 0 ? (
        <p className="muted">No custom rates.</p>
      ) : (
        <div className="table-scroll">
        <table className="activities">
          <thead>
            <tr>
              <th>Activity</th>
              <th>An hour</th>
              <th>Setup hours</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {customRates.map((a) => (
              <tr key={a.name}>
                <td>{a.name}</td>
                <td>{a.cph_is_custom ? (a.cph ?? "none") : "default"}</td>
                <td>{a.extra_is_custom ? a.extra_hours : "default"}</td>
                <td>
                  <button type="button" disabled={clearRate.isPending} onClick={() => clearRate.mutate(a.name)}>
                    Reset
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      <h2>Slots you ticked yourself</h2>
      {overrides.length === 0 ? (
        <p className="muted">None. Everything comes from Temple.</p>
      ) : (
        <div className="table-scroll">
        <table className="activities">
          <thead>
            <tr>
              <th>Item</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {overrides.map((s) => (
              <tr key={s.item_id}>
                <td>{s.name}</td>
                <td>
                  <button type="button" disabled={clearItem.isPending} onClick={() => clearItem.mutate(s.item_id)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      <h2>Unmatched settings</h2>
      <p className="muted">Rates and ticks for something the sheet has since renamed or removed.</p>
      {orphans.data && orphans.data.rates.length === 0 && orphans.data.items.length === 0 && (
        <p className="muted">None.</p>
      )}
      {orphans.data && orphans.data.rates.length > 0 && (
        <div className="table-scroll">
        <table className="activities">
          <thead>
            <tr>
              <th>Activity</th>
              <th>An hour</th>
              <th>Setup hours</th>
              <th />
              <th />
            </tr>
          </thead>
          <tbody>
            {orphans.data.rates.map((o) => (
              <tr key={o.activity_name}>
                <td>{o.activity_name}</td>
                <td>{show(o.cph)}</td>
                <td>{show(o.extra_hours)}</td>
                <td>
                  <select
                    aria-label={`Re-assign ${o.activity_name}`}
                    value=""
                    disabled={reassign.isPending}
                    onChange={(e) => {
                      const target = e.target.value;
                      if (!target) return;
                      const existing = (activities.data ?? []).find((a) => a.name === target);
                      if (
                        existing &&
                        (existing.cph_is_custom || existing.extra_is_custom) &&
                        !window.confirm(
                          `"${target}" already has a custom rate. Overwrite it with this one?`,
                        )
                      )
                        return;
                      reassign.mutate({
                        from: o.activity_name,
                        to: target,
                        body: { cph: o.cph, extra_hours: o.extra_hours },
                      });
                    }}
                  >
                    <option value="">Re-assign to…</option>
                    {names.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <button
                    type="button"
                    disabled={clearRate.isPending}
                    onClick={() => clearRate.mutate(o.activity_name)}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
      {orphans.data && orphans.data.items.length > 0 && (
        <div className="table-scroll">
        <table className="activities">
          <thead>
            <tr>
              <th>Item id</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {orphans.data.items.map((o) => (
              <tr key={o.item_id}>
                <td>{o.item_id}</td>
                <td>
                  <button type="button" disabled={clearItem.isPending} onClick={() => clearItem.mutate(o.item_id)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </section>
  );
}
