import { useSetGoal, useSetOwned, useSlots } from "../api/hooks";
import { friendlyHours, gp } from "../lib/friendly";
import { Sheet } from "./Sheet";
import { ItemIcon, OpenLink, Rarity, WikiLink } from "./ui";

export function SlotSheet({ rsn, itemId, onClose }: { rsn: string; itemId: number; onClose: () => void }) {
  const slots = useSlots(rsn);
  const setGoal = useSetGoal(rsn);
  const setOwned = useSetOwned(rsn);
  const s = slots.data?.find((x) => x.item_id === itemId);
  return (
    <Sheet label={s?.name ?? "Slot"} onClose={onClose}>
      {slots.isLoading && <p>Loading...</p>}
      {slots.isError && <p className="error">{slots.error.message}</p>}
      {slots.data && !s && <p>That slot isn't in the current data.</p>}
      {s && (
        <>
          <div className="slot-head">
            <ItemIcon id={s.item_id} size={64} />
            <div>
              <h2 className="sheet-title">{s.name}</h2>
              <Rarity pct={s.completion_pct} long /> <WikiLink id={s.item_id}>Open on the wiki</WikiLink>
            </div>
          </div>
          {s.completed ? (
            <p className="lead ok">
              ✓ In your log
              {s.source === "override" && " (you ticked it)"}
              {s.obtained_at && `, recorded ${new Date(s.obtained_at).toLocaleDateString()}`}
            </p>
          ) : (
            <p className="lead">
              About <strong>{friendlyHours(s.hours)}</strong> on average
              {s.locked && ", including the tiers before it"}
            </p>
          )}
          {s.price !== null && (
            <p className="muted">
              Worth about {gp(s.price)} on the Grand Exchange. Buying one doesn't fill the slot.
            </p>
          )}
          {s.tabs.length > 0 && <p className="muted">Log section: {s.tabs.join(", ")}</p>}
          {s.activities.length > 0 && (
            <>
              <h3>Where to get it</h3>
              <ul className="routes">
                {s.activities.map((a, i) => (
                  <li key={a}>
                    <OpenLink activity={a}>{a}</OpenLink>
                    {i === 0 && s.activities.length > 1 && <span className="tag">best for you</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="row">
            {!s.completed && (
              <button
                type="button"
                className={s.goal ? "on" : ""}
                aria-pressed={s.goal}
                onClick={() => setGoal.mutate({ kind: "slot", ref: s.item_id, on: !s.goal })}
              >
                {s.goal ? "★ Pinned" : "☆ Pin as a goal"}
              </button>
            )}
          </div>
          {(s.overridden || !s.completed) && (
            <label className="check">
              <input
                type="checkbox"
                checked={s.overridden}
                onChange={(e) => setOwned.mutate({ itemId: s.item_id, on: e.target.checked })}
              />{" "}
              I have this, Temple just doesn't know yet
            </label>
          )}
          {setOwned.isError && <p className="error">{setOwned.error.message}</p>}
        </>
      )}
    </Sheet>
  );
}
