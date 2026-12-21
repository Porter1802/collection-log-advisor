/** Comparator factory: nulls (and optionally done rows) always last, in both directions. */
export interface Sortable {
  done: boolean;
}

export function compareNullsLast<T extends Sortable>(
  value: (row: T) => number | string | null,
  desc: boolean,
  doneLast = false,
): (a: T, b: T) => number {
  return (a, b) => {
    if (doneLast && a.done !== b.done) return a.done ? 1 : -1;
    const va = value(a);
    const vb = value(b);
    const na = va === null || va === undefined;
    const nb = vb === null || vb === undefined;
    if (na || nb) return na === nb ? 0 : na ? 1 : -1;
    let c: number;
    if (typeof va === "string" && typeof vb === "string") c = va.localeCompare(vb);
    else c = (va as number) - (vb as number);
    return desc ? -c : c;
  };
}

/** Pure sort; returns a new array. Stable. */
export function sortRows<T extends Sortable>(
  rows: T[],
  value: (row: T) => number | string | null,
  desc: boolean,
  doneLast = false,
): T[] {
  return [...rows].sort(compareNullsLast(value, desc, doneLast));
}
