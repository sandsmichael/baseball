import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { columnsFromMeta } from "@/components/data/columns"
import { Button } from "@/components/ui/button"
import { api, errorText } from "@/lib/api"
import type { StatRow, StatTable } from "../api"
import { SeasonTable } from "./SeasonTable"
import { Segmented } from "./controls"

type History = { status: "available" | "unresolved"; message?: string; stats: Partial<Record<"bat" | "pit", StatTable>>; source_url?: string; updated_at?: string }

export function PlayerSeasonHistory({ id, prospect = false, season, listId, pitcher = false, onlyKind }: {
  id: string; prospect?: boolean; season?: number; listId?: string; pitcher?: boolean; onlyKind?: "bat" | "pit"
}) {
  const [kind, setKind] = useState(pitcher ? "pit" : "bat")
  const query = useQuery({
    queryKey: ["research", "season-history", prospect, id, season, listId],
    queryFn: ({ signal }) => api.get<History>(`/research/${prospect ? "prospects/" : ""}players/${encodeURIComponent(id)}/stats-history`, { season, list_id: listId }, { signal }),
    staleTime: 30 * 60_000,
  })
  const available = (["bat", "pit"] as const).filter(key => (!onlyKind || key === onlyKind) && query.data?.stats[key]?.rows.length)
  const selected = available.find(key => key === kind) ?? available[0]
  const table = selected ? query.data?.stats[selected] : undefined
  return <section aria-label="Season-by-season player statistics" className="mb-6 space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-lg font-semibold">Season-by-season stats</h2>
      {available.length > 1 && <Segmented value={selected!} onChange={setKind} options={available.map(value => ({ value, label: value === "bat" ? "Batting" : "Pitching" }))} />}
    </div>
    {query.isPending ? <p role="status" className="text-sm text-muted-foreground">Loading career stats across MLB and the minor leagues…</p> : query.isError ?
      <p role="alert" className="text-sm text-destructive">{errorText(query.error)} <Button variant="outline" size="sm" onClick={() => void query.refetch()}>Retry stats</Button></p> :
      query.data.status === "unresolved" ? <p className="text-sm text-muted-foreground">{query.data.message}</p> : table ? <>
        <p className="text-xs text-muted-foreground">{selected === "bat" ? "Batting" : "Pitching"} · Regular season · One row per year, level, and team. Promotions and team changes appear as separate rows.</p>
        <SeasonTable columns={columnsFromMeta<StatRow>(table.columns, { sticky: ["Season"] })} rows={table.rows} />
        <p className="text-xs text-muted-foreground"><a className="text-primary hover:underline" href={query.data.source_url} target="_blank" rel="noreferrer">MLB / MiLB statistics ↗</a>{query.data.updated_at && ` · Updated ${new Date(query.data.updated_at).toLocaleDateString()}`}</p>
      </> : <p className="text-sm text-muted-foreground">No MLB or minor-league regular-season stats are available for this player{season ? ` through ${season}` : ""}.</p>}
  </section>
}
