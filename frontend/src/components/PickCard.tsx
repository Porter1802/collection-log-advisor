import type { Pick } from "../api/types";
import { chancePct, friendlyHours, rarityText } from "../lib/friendly";
import { ItemIcon, OpenLink, Rarity } from "./ui";

const TITLE: Record<Pick["kind"], string> = {
  quick: "Most new slots",
  catchup: "Catch-up",
  rare: "Rare, but quick",
  goal: "Your goal",
};

function why(p: Pick): string {
  if (p.kind === "quick") return `${p.slots_left} ${p.slots_left === 1 ? "slot" : "slots"} left here.`;
  if (p.completion_pct === null) return "";
  if (p.kind === "rare") return `Only ${rarityText(p.completion_pct)} of players have it.`;
  return `${rarityText(p.completion_pct)} of players have it.`;
}

/** What a session of this length gets you, in words. */
export function outlook(p: Pick, session: string): string {
  if (p.kind === "quick" && p.expected >= 1.5) return `About ${Math.round(p.expected)} new slots in ${session}`;
  if (p.chance > 0) {
    if (p.chance >= 0.95) return `Should land in ${session}`;
    return `${chancePct(p.chance)} chance in ${session}`;
  }
  if (p.share > 0) return `${chancePct(p.share)} of the way there in ${session}`;
  return `About ${friendlyHours(p.hours)} in all`;
}

interface Props {
  pick: Pick | undefined;
  kind: Pick["kind"];
  session: string;
  empty: string;
  canReroll: boolean;
  onReroll: () => void;
  onHide: (activity: string) => void;
  onPin: (p: Pick) => void;
}

export function PickCard({ pick: p, kind, session, empty, canReroll, onReroll, onHide, onPin }: Props) {
  return (
    <article className={`pick ${kind}`}>
      <h3 className="pick-kind">{TITLE[kind]}</h3>
      {!p ? (
        <p className="muted">{empty}</p>
      ) : (
        <>
          <OpenLink activity={p.activity} className="pick-link">
            <ItemIcon id={p.item_id} size={72} />
            <span className="pick-item">{p.any_slot ? p.activity : p.item_name}</span>
          </OpenLink>
          <p className="pick-where">
            {p.any_slot ? <>Next up: {p.item_name}</> : p.activity}
          </p>
          <p className="pick-odds">{outlook(p, session)}</p>
          <p className="pick-why">
            {why(p)} {p.any_slot && <Rarity pct={p.completion_pct} long />}
          </p>
          {p.note && <p className="pick-note">{p.note}</p>}
          <div className="row pick-actions">
            <button type="button" onClick={onReroll} disabled={!canReroll}>
              Another
            </button>
            <button type="button" className="ghost" onClick={() => onPin(p)}>
              ☆ Pin
            </button>
            <button type="button" className="ghost" onClick={() => onHide(p.activity)}>
              Not interested
            </button>
          </div>
        </>
      )}
    </article>
  );
}
