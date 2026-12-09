import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { api } from "@/lib/api"

export type WatchlistKind = "prospects" | "cards"
export type Watchlist = { id: string; name: string; kind: WatchlistKind }
const base = "/research/prospects/watchlists"
const listsKey = ["collectables", "watchlists"]
export function useWatchlists() {
  return useQuery({ queryKey: listsKey, queryFn: ({ signal }) => api.get<{ rows: Watchlist[] }>(base, undefined, { signal }) })
}
export function useCreateWatchlist() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string; kind: WatchlistKind }) => api.post<Watchlist>(base, body),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: listsKey }) },
  })
}
