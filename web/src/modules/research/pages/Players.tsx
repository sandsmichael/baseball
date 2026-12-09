import { ChevronRight, Search, Users } from "lucide-react"
import { useMemo, useState } from "react"
import { Link } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { ErrorState } from "@/components/data/ErrorState"
import { PageHeader } from "@/components/layout/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"
import { usePlayerSearch, useSeasons } from "../api"
import { searchResultHref, useDebounced, useParam } from "../lib"

const EXAMPLES = ["Babe Ruth", "Shohei Ohtani", "Ken Griffey", "Pedro Martinez", "Mike Trout"]

export default function PlayersSearch() {
  const [qParam, setQParam] = useParam("q", "")
  const [q, setQ] = useState(qParam)
  const debounced = useDebounced(q.trim(), 250)
  const seasons = useSeasons()
  const query = usePlayerSearch(debounced, 50)
  const current = seasons.data?.current

  const update = (v: string) => {
    setQ(v)
    setQParam(v.trim() || null)
  }

  const players = useMemo(() => {
    if (debounced.length < 2) return []
    // Stable re-rank: names containing a query word exactly (e.g. "Ruth" for "ruth") come first.
    const words = debounced.toLowerCase().split(/\s+/)
    const exact = (name: string) =>
      name
        .toLowerCase()
        .split(/[\s.'-]+/)
        .some((w) => words.includes(w))
    const list = query.data?.players ?? []
    return [...list.filter((p) => exact(p.name)), ...list.filter((p) => !exact(p.name))]
  }, [debounced, query.data])

  return (
    <>
      <PageHeader title="Players" description="Search every player in MLB history (Chadwick register)." />

      <div className="relative mb-5 max-w-xl">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          autoFocus
          value={q}
          onChange={(e) => update(e.target.value)}
          placeholder="Player name…"
          className="h-10 pl-9"
          aria-label="Search players"
        />
      </div>

      {debounced.length < 2 ? (
        <EmptyState
          icon={Users}
          title="Find a player"
          description="Type at least two characters. Every word must match; accents are ignored."
          action={
            <div className="flex flex-wrap justify-center gap-1.5">
              {EXAMPLES.map((e) => (
                <button
                  key={e}
                  type="button"
                  onClick={() => update(e)}
                  className="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                >
                  {e}
                </button>
              ))}
            </div>
          }
        />
      ) : query.isError ? (
        <ErrorState error={query.error} title="Search failed" onRetry={() => void query.refetch()} />
      ) : query.isPending ? (
        <div className="divide-y rounded-lg border">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="flex items-center justify-between px-4 py-3">
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-4 w-20" />
            </div>
          ))}
        </div>
      ) : players.length === 0 ? (
        <EmptyState icon={Search} title="No players found" description={`Nothing matches “${debounced}”.`} />
      ) : (
        <div className={cn("transition-opacity", query.isFetching && "opacity-60")}>
          <div className="mb-2 text-xs text-muted-foreground tabular">
            {players.length} {players.length === 1 ? "player" : "players"}
            {players.length === 50 && " (showing first 50 — refine your search)"}
          </div>
          <ul className="divide-y overflow-hidden rounded-lg border">
            {players.map((p) => {
              const linkable = p.id ?? p.mlbam_id
              const active = current !== undefined && p.last_season !== null && p.last_season >= current - 1
              const body = (
                <>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-medium">{p.name}</span>
                      {active && (
                        <Badge variant="secondary" className="h-4.5 px-1.5 text-[10px]">
                          Active
                        </Badge>
                      )}
                    </div>
                    <div className="text-xs text-muted-foreground tabular">
                      {p.years ?? "—"}
                      {p.id ? ` · FanGraphs ${p.id}` : ""}
                      {p.mlbam_id ? ` · MLBAM ${p.mlbam_id}` : ""}
                    </div>
                  </div>
                  {linkable && <ChevronRight className="size-4 shrink-0 text-muted-foreground" />}
                </>
              )
              const cls = "flex items-center justify-between gap-3 px-4 py-2.5"
              return (
                <li key={`${p.id}-${p.mlbam_id}-${p.name}`}>
                  {linkable ? (
                    <Link to={searchResultHref(p)} className={cn(cls, "transition-colors hover:bg-muted/60")}>
                      {body}
                    </Link>
                  ) : (
                    <div className={cn(cls, "opacity-60")} title="No stats available for this player">
                      {body}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </>
  )
}
