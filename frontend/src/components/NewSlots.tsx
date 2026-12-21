import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { keys } from "../api/keys";
import type { Drop } from "../api/types";
import { newSince } from "../lib/newSlots";
import { ItemIcon, OpenLink, Rarity } from "./ui";

const SHOWN = 6;

/** A nod to the in-game "New item added to your collection log" popup. */
export function NewSlots({ rsn }: { rsn: string }) {
  const drops = useQuery({ queryKey: keys.drops(rsn), queryFn: () => api.drops(rsn) });
  const [fresh, setFresh] = useState<Drop[]>([]);

  useEffect(() => {
    if (!drops.data) return;
    const key = `cla:seen:${rsn.trim().toLowerCase()}`;
    try {
      const before = localStorage.getItem(key);
      const { fresh: found, seen } = newSince(drops.data, before);
      if (seen !== null && seen !== before) localStorage.setItem(key, seen);
      if (found.length) setFresh(found);
    } catch {
      // no storage: skip the celebration
    }
  }, [drops.data, rsn]);

  if (fresh.length === 0) return null;
  return (
    <section className="celebrate" role="status">
      <h2>{fresh.length === 1 ? "New slot!" : `${fresh.length} new slots!`}</h2>
      <ul className="drop-strip">
        {fresh.slice(0, SHOWN).map((d) => (
          <li key={d.item_id}>
            <OpenLink slot={d.item_id}>
              <ItemIcon id={d.item_id} size={40} />
              <span>{d.name}</span>
            </OpenLink>
            <Rarity pct={d.completion_pct} long />
          </li>
        ))}
      </ul>
      {fresh.length > SHOWN && <p>and {fresh.length - SHOWN} more</p>}
      <button type="button" className="ghost" onClick={() => setFresh([])}>
        Nice
      </button>
    </section>
  );
}
