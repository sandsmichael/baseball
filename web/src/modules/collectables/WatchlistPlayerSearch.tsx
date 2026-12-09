import { useState } from "react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useProspects, useProspectWatchlist, useSetProspectWatched } from "../research/api"

const normalizeName = (name: string) => name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase()

export function WatchlistPlayerSearch({ listId }: { listId: string }) {
  const [search, setSearch] = useState("")
  const hitters = useProspects("reports", undefined, "bat")
  const pitchers = useProspects("reports", undefined, "pit")
  const watchlist = useProspectWatchlist(listId)
  const mutation = useSetProspectWatched(listId)
  const term = normalizeName(search.trim())
  const loading = hitters.isPending || pitchers.isPending
  const failed = hitters.isError || pitchers.isError
  const results = [hitters, pitchers].flatMap(({ data }) =>
    (data?.rows ?? []).map((player) => ({ player, season: data!.season })),
  ).filter(({ player }) => normalizeName(player.Name).includes(term))
    .sort((a, b) => a.player.Name.localeCompare(b.player.Name))
  const visible = results.slice(0, 20)

  return <section className="mb-6 rounded-lg border p-4" aria-label="Add a player to your watchlist">
    <label htmlFor="watchlist-player-search" className="mb-2 block text-sm font-medium">Add a player</label>
    <Input id="watchlist-player-search" type="search" value={search}
      onChange={(event) => setSearch(event.target.value)} placeholder="Search prospects by name…"
      aria-describedby="watchlist-search-help" />
    <p id="watchlist-search-help" className="mt-2 text-xs text-muted-foreground">Type at least two characters to search this season’s hitters and pitchers.</p>
    {term.length >= 2 && <div className="mt-3" aria-live="polite">
      {loading ? <p className="text-sm text-muted-foreground">Searching players…</p>
        : failed ? <div className="flex items-center gap-3 text-sm">
          <span>Couldn’t load players.</span>
          <Button variant="outline" size="sm" onClick={() => { void hitters.refetch(); void pitchers.refetch() }}>Retry search</Button>
        </div>
        : visible.length === 0 ? <p className="text-sm text-muted-foreground">No matching prospects found. Try another name.</p>
        : <>
          <ul className="max-h-80 divide-y overflow-y-auto">
            {visible.map(({ player, season }) => {
              const watched = watchlist.data?.rows.some((entry) => entry.prospect_id === player.prospect_id)
              const saving = mutation.isPending && mutation.variables.id === player.prospect_id
              return <li key={player.prospect_id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="font-medium">{player.Name}</p>
                  <p className="text-xs text-muted-foreground">{[player.Team, player.Pos, player.Level].filter(Boolean).join(" · ")}</p>
                </div>
                <Button variant="outline" size="sm" className="shrink-0"
                  disabled={watched || mutation.isPending || !watchlist.data || watchlist.isError}
                  aria-label={watched ? `${player.Name} is on your watchlist` : `Add ${player.Name} to watchlist`}
                  onClick={() => mutation.mutate({ id: player.prospect_id, season, watched: true }, {
                    onSuccess: () => toast.success(`${player.Name} added to watchlist`),
                    onError: (error) => toast.error(error.message),
                  })}>
                  {saving ? "Saving…" : watched ? "On watchlist" : "Add to watchlist"}
                </Button>
              </li>
            })}
          </ul>
          {results.length > visible.length && <p className="mt-2 text-xs text-muted-foreground">Showing the first 20 matches. Keep typing to narrow your search.</p>}
        </>}
    </div>}
  </section>
}
