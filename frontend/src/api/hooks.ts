import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import { keys } from "./keys";
import type { SlotRow } from "./types";

export const useSlots = (rsn: string) =>
  useQuery({ queryKey: keys.slots(rsn), queryFn: () => api.slots(rsn) });

export const useActivities = (rsn: string) =>
  useQuery({ queryKey: keys.activities(rsn), queryFn: () => api.activities(rsn) });

/** Pin or unpin a slot or activity. */
export function useSetGoal(rsn: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { kind: "slot" | "activity"; ref: string | number; on: boolean }) =>
      api.setGoal(rsn, v.kind, v.ref, v.on),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) }),
  });
}

/** "Not interested" for an activity, and its undo. */
export function useSetHidden(rsn: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { name: string; on: boolean }) => api.setHidden(rsn, v.name, v.on),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.rsnComputed(rsn) }),
  });
}

/** "I have this", for slots Temple doesn't know about. Updates the list straight away. */
export function useSetOwned(rsn: string) {
  const qc = useQueryClient();
  return useMutation({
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
}
