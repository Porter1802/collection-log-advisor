import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { keys } from "../api/keys";

/** Manual "re-import the sheet now". Disabled while an import is running. */
export function RefreshButton({ label = "Refresh sheet" }: { label?: string }) {
  const qc = useQueryClient();
  const dataset = useQuery({ queryKey: keys.dataset, queryFn: api.dataset });
  const refresh = useMutation({
    mutationFn: api.refreshDataset,
    onSettled: () => qc.invalidateQueries({ queryKey: keys.dataset }),
  });
  const running = dataset.data?.refreshing ?? false;
  return (
    <span className="refresh">
      <button type="button" disabled={running || refresh.isPending} onClick={() => refresh.mutate()}>
        {running ? "Importing..." : label}
      </button>
      {refresh.isError && <span className="error"> {refresh.error.message}</span>}
    </span>
  );
}
