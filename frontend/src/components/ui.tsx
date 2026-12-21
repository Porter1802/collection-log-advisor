import { useState, type ReactNode } from "react";
import { Link, useLocation, type LinkProps } from "react-router";
import { rarityBand, rarityText } from "../lib/friendly";

export function ItemIcon({ id, size = 32 }: { id: number; size?: number }) {
  const [failed, setFailed] = useState(false);
  return (
    <span className="icon" style={{ width: size, height: size }}>
      {!failed && <img src={`/api/icon/${id}`} alt="" loading="lazy" onError={() => setFailed(true)} />}
    </span>
  );
}

/** How many players have a slot. Always carries its number, so colour is never the only cue. */
export function Rarity({ pct, long = false }: { pct: number | null; long?: boolean }) {
  const label = pct === null ? "Unknown" : `${rarityText(pct)}${long ? " have it" : ""}`;
  const title =
    pct === null
      ? "The wiki has no figure for this slot yet"
      : `${rarityText(pct)} of players tracked by the OSRS Wiki have this slot`;
  return (
    <span className={`rarity ${rarityBand(pct)}`} title={title}>
      {label}
    </span>
  );
}

export function Ring({ fraction, size = 72, children }: { fraction: number; size?: number; children?: ReactNode }) {
  const r = 42;
  const len = 2 * Math.PI * r;
  return (
    <span className="ring" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r={r} className="ring-track" />
        <circle
          cx="50"
          cy="50"
          r={r}
          className={fraction >= 1 ? "ring-fill full" : "ring-fill"}
          strokeDasharray={`${len * Math.min(1, fraction)} ${len}`}
          transform="rotate(-90 50 50)"
        />
      </svg>
      <span className="ring-text">{children}</span>
    </span>
  );
}

export function Meter({ have, total }: { have: number; total: number }) {
  return (
    <span className="meter">
      <span className="meter-track">
        <span
          className={have >= total ? "meter-fill full" : "meter-fill"}
          style={{ width: `${total ? (have / total) * 100 : 0}%` }}
        />
      </span>
      <span className="meter-text">
        {have}/{total}
      </span>
    </span>
  );
}

export const wikiItemUrl = (id: number) =>
  `https://oldschool.runescape.wiki/w/Special:Lookup?type=item&id=${id}`;

export function WikiLink({ id, children = "Wiki" }: { id: number; children?: ReactNode }) {
  return (
    <a href={wikiItemUrl(id)} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

/** Opens an activity or slot over the current page. Lives in the URL, so Back closes it. */
export function OpenLink({
  activity,
  slot,
  ...rest
}: { activity?: string; slot?: number } & Omit<LinkProps, "to" | "slot">) {
  const { search } = useLocation();
  const next = new URLSearchParams(search);
  next.delete("activity");
  next.delete("slot");
  if (activity !== undefined) next.set("activity", activity);
  if (slot !== undefined) next.set("slot", String(slot));
  return <Link {...rest} to={{ search: next.toString() }} preventScrollReset />;
}

export function PinButton({ on, onToggle, name }: { on: boolean; onToggle: () => void; name: string }) {
  return (
    <button
      type="button"
      className={`pin${on ? " on" : ""}`}
      aria-pressed={on}
      aria-label={`Pin ${name} as a goal`}
      title={on ? "Remove from goals" : "Pin as a goal"}
      onClick={(e) => {
        e.stopPropagation();
        onToggle();
      }}
    >
      {on ? "★" : "☆"}
    </button>
  );
}
