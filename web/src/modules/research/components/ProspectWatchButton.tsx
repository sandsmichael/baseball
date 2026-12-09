import { Star } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { useProspectWatchlist, useSetProspectWatched } from "../api"

export function ProspectWatchButton({ id, season, name, compact = false, listId = "prospects" }: { listId?: string; id: string; season: number; name: string; compact?: boolean }) {
  const query = useProspectWatchlist(listId)
  const mutation = useSetProspectWatched(listId)
  const watched = query.data?.rows.some((p) => p.prospect_id === id) ?? false
  const label = `${watched ? "Remove" : "Add"} ${name} ${watched ? "from" : "to"} watchlist`
  return <Button variant="outline" size={compact ? "icon-sm" : "sm"} aria-label={label} aria-pressed={watched}
    disabled={query.isPending || mutation.isPending} title={query.isError ? "Retry loading watchlist" : label}
    onClick={() => {
      if (query.isError) { void query.refetch(); return }
      mutation.mutate({ id, season, watched: !watched }, {
        onSuccess: () => toast.success(watched ? "Removed from watchlist" : "Prospect and profile saved locally"),
        onError: (error) => toast.error(error.message),
      })
    }}>
    <Star className={watched ? "fill-amber-400 text-amber-500" : ""} />
    {!compact && (mutation.isPending ? "Saving…" : watched ? "On watchlist" : "Add to watchlist")}
  </Button>
}
