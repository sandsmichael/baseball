import { StatLabel } from "@/components/data/StatLabel"
import { GradeSourceSelect, GradeSourceStatus, useGradeSource, usePipelineGrades } from "../research/components/GradeSource"
import { withGradeSource } from "../research/gradeSource"
import { useMemo } from "react"
import { WatchlistPlayerSearch } from "./WatchlistPlayerSearch"
import { Link } from "react-router"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { columnsFromMeta } from "@/components/data/columns"
import { useProspectWatchlist, type WatchedProspect } from "../research/api"
import { Query } from "../research/components/Query"
import { Field, FilterBar, Segmented } from "../research/components/controls"
import { useParam } from "../research/lib"

export default function ProspectWatchlist({ listId }: { listId: string }) {
  const query = useProspectWatchlist(listId)
  const [gradeSource] = useGradeSource()
  const pipeline = usePipelineGrades(undefined, gradeSource === "pipeline", listId)
  const [kind, setKind] = useParam("kind", "all")
  const rows = useMemo(() => (query.data?.rows ?? []).filter((p) => {
    const pitcher = /(?:^|\/)(?:LHP|RHP|SP|RP|P|MIRP|SIRP)(?:\/|$)/.test(p.Pos ?? "")
    return kind === "all" || (kind === "pit" ? pitcher : !pitcher)
  }).map(row => withGradeSource(row, gradeSource, pipeline.data?.rows[row.prospect_id]?.player)), [query.data, kind, gradeSource, pipeline.data])
  const columns = useMemo(() => columnsFromMeta<WatchedProspect>([
    { key: "overall_rank", label: "Rank", format: "int" }, { key: "Team", label: "Org", format: "str" },
    { key: "Name", label: "Player", format: "str" }, { key: "Pos", format: "str" },
    { key: "Level", label: "Lvl", format: "str" }, { key: "FV", label: gradeSource === "pipeline" ? "MLB overall" : "FG FV", format: "str" },
    { key: "ETA", format: "str" }, { key: "season", label: "Season", format: "int" },
    { key: "saved_at", label: "Saved", format: "str" },
  ], { links: { Name: (p) => `/collectables/watchlist/${encodeURIComponent(p.prospect_id)}?list=${encodeURIComponent(listId)}` }, overrides: {
    ...(gradeSource === "pipeline" ? { FV: { header: () => <StatLabel statKey="pipeline.overall" label="MLB overall" fallbackDescription="MLB Pipeline projected overall scouting grade on the 20–80 scale." /> } } : {}),
    saved_at: { cell: ({ row }) => new Date(row.original.saved_at).toLocaleDateString() },
  } }), [listId, gradeSource])
  return <>
    <p className="mb-4 text-sm text-muted-foreground">Saved profiles remain available even if the source changes. <Link className="text-primary hover:underline" to="/research/prospects/rankings">Browse prospects →</Link></p>
    <WatchlistPlayerSearch listId={listId} />
    <FilterBar><GradeSourceSelect /><Field label="Player type"><Segmented value={kind} onChange={setKind} options={[{ value: "all", label: "All" }, { value: "bat", label: "Hitters" }, { value: "pit", label: "Pitchers" }]} /></Field></FilterBar>
    {gradeSource === "pipeline" && <GradeSourceStatus query={pipeline} />}
    <Query query={query} errorTitle="Couldn't load watchlist">{(data) => data.rows.length === 0
      ? <EmptyState title="Your watchlist is empty" description="Search for a player above and select Add to watchlist to save them here." />
      : <DataTable fitWidth key={`${kind}-${gradeSource}`} data={rows} columns={columns} pageSize={25} getRowId={(p) => p.prospect_id} searchPlaceholder="Search your watchlist…" />}
    </Query>
  </>
}
