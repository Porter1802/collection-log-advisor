import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { keys } from "../api/keys";
import { formatHours } from "../lib/format";
import type { ActivityResult } from "../api/types";

interface Props {
  rsn: string | undefined; // undefined = browse mode (read-only)
  row: ActivityResult;
  onClose: () => void;
}

function Times({ r }: { r: ActivityResult }) {
  return (
    <p>
      Time to next slot: <strong>{formatHours(r.time_next_hours, r.done)}</strong>
      {" · "}
      Sheet method: <strong>{formatHours(r.time_next_sheet_hours, r.done)}</strong>
    </p>
  );
}

export function ActivityDrawer({ rsn, row, onClose }: Props) {
  return (
    <aside className="drawer" aria-label="Activity detail">
      <div className="drawer-head">
        <h3>{row.name}</h3>
        <button type="button" onClick={onClose} aria-label="Close">
          Close
        </button>
      </div>
      {rsn === undefined ? (
        <>
          <Times r={row} />
          <p>
            Slots: {row.slots_left}/{row.slots_total} left · {row.pct_complete.toFixed(1)}% complete
          </p>
          <p className="muted">Open an RSN to see item details and edit rates.</p>
        </>
      ) : (
        <RsnDetail rsn={rsn} row={row} />
      )}
    </aside>
  );
}

function RsnDetail({ rsn, row }: { rsn: string; row: ActivityResult }) {
  const qc = useQueryClient();
  const detail = useQuery({
    queryKey: keys.detail(rsn, row.name),
    queryFn: () => api.activityDetail(rsn, row.name),
  });
  const d = detail.data;
  const [cph, setCph] = useState("");
  const [extra, setExtra] = useState("");
  useEffect(() => {
    if (d) {
      setCph(d.result.cph === null ? "" : String(d.result.cph));
      setExtra(String(d.result.extra_hours));
    }
  }, [d]);

  const invalidate = () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) });
  const save = useMutation({
    mutationFn: () => {
      if (!d) throw new Error("not loaded");
      const c = cph.trim() === "" ? null : Number(cph);
      const e = extra.trim() === "" ? null : Number(extra);
      // Only send values that differ from the sheet defaults, so unchanged fields stay uncustomised.
      return api.setRate(rsn, row.name, {
        cph: c !== null && c !== d.default_cph ? c : null,
        extra_hours: e !== null && e !== d.default_extra_hours ? e : null,
      });
    },
    onSuccess: invalidate,
  });
  const reset = useMutation({
    mutationFn: () => api.clearRate(rsn, row.name),
    onSuccess: invalidate,
  });

  if (detail.isLoading) return <p>Loading...</p>;
  if (detail.isError) return <p className="error">{detail.error.message}</p>;
  if (!d) return null;
  const custom = d.result.cph_is_custom || d.result.extra_is_custom;
  const invalid =
    (cph.trim() !== "" && !(Number(cph) >= 0)) || (extra.trim() !== "" && !(Number(extra) >= 0));

  return (
    <>
      <Times r={d.result} />
      <form
        className="rate-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label>
          Completions/hr {d.result.cph_is_custom && <span className="custom">custom</span>}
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
          Extra hours {d.result.extra_is_custom && <span className="custom">custom</span>}
          <input
            type="number"
            min={0}
            step="any"
            value={extra}
            onChange={(e) => setExtra(e.target.value)}
          />
        </label>
        <div className="row">
          <button type="submit" disabled={save.isPending || invalid}>
            Save
          </button>
          {custom && (
            <button type="button" disabled={reset.isPending} onClick={() => reset.mutate()}>
              Reset
            </button>
          )}
        </div>
        {save.isError && <p className="error">{save.error.message}</p>}
        {reset.isError && <p className="error">{reset.error.message}</p>}
      </form>
      {d.notes && <p className="muted">{d.notes}</p>}
      <table className="items">
        <thead>
          <tr>
            <th>Item</th>
            <th>State</th>
            <th>Category</th>
            <th>K</th>
          </tr>
        </thead>
        <tbody>
          {d.items.map((it) => (
            <tr key={it.item_id}>
              <td>{it.name}</td>
              <td>
                <span className={`badge ${it.state}`}>{it.state}</span>
              </td>
              <td>{it.category}</td>
              <td>{it.k}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
