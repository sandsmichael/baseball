import { leaderboardColumns } from "./leaderboardColumns"
import { StatScale } from "./StatScale"
import { useMemo } from "react"
import { columnsFromMeta } from "@/components/data/columns"
import { DataTable } from "@/components/data/DataTable"
import { StatLabel } from "@/components/data/StatLabel"
import { EmptyState } from "@/components/data/EmptyState"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useLeaderboardProjections, useProjectionSystems, type StatRow } from "../api"
import { Field, FilterBar, Segmented } from "./controls"
import { Query } from "./Query"
import { playerHref, useParam } from "../lib"

const VIEWS = [
  { value: "counting", label: "Counting stats" },
  { value: "rates", label: "Rates & value" },
  { value: "extras", label: "Provider extras" },
]
const IDENTITY = ["Name", "Team", "minpos"]
const GROUPS: Record<string, string[]> = {
  counting: ["G", "PA", "AB", "H", "1B", "2B", "3B", "HR", "R", "RBI", "BB", "IBB", "SO", "HBP", "SF", "SH", "GDP", "SB", "CS"],
  rates: ["AVG", "OBP", "SLG", "OPS", "BB%", "K%", "BB/K", "ISO", "BABIP", "wOBA", "wRC+", "WAR"],
}
const PITCHING_GROUPS: Record<string, string[]> = {
  counting: ["G", "GS", "IP", "W", "L", "SV", "HLD", "SO", "H", "BB", "HBP", "ER"],
  rates: ["ERA", "WHIP", "FIP", "xFIP", "K/9", "BB/9", "HR/9", "K%", "BB%", "WAR"],
}
const ORGANIZED = new Set([...IDENTITY, ...Object.values(GROUPS).flat(), ...Object.values(PITCHING_GROUPS).flat()])
export function ProjectionLeaderboard({ kind = "bat" }: { kind?: "bat" | "pit" }) {
  const [system, setSystem] = useParam("system", "atc")
  const [view, setView] = useParam("projection_view", "counting")
  const groups = kind === "pit" ? PITCHING_GROUPS : GROUPS
  const systems = useProjectionSystems()
  const query = useLeaderboardProjections(kind, system)
  const provider = systems.data?.systems.find((s) => s.key === system)?.label ?? system
  const selectedView = VIEWS.some((v) => v.value === view) ? view : "counting"
  const columns = useMemo(() => {
    const available = query.data?.columns ?? []
    const keys = [...IDENTITY, ...(selectedView === "extras"
      ? available.map((c) => c.key).filter((key) => !ORGANIZED.has(key))
      : groups[selectedView])]
    const meta = leaderboardColumns(keys.flatMap((key) => available.filter((c) => c.key === key)))
    return columnsFromMeta<StatRow>(meta, {
      heatmapRows: query.data?.rows,
      links: { Name: playerHref }, sticky: ["Name"],
      overrides: Object.fromEntries(meta.map((c) => [c.key, {
        ...(c.key.endsWith("_rank") ? { sortDescFirst: false } : {}),
        header: () => <StatLabel statKey={c.key} label={c.label ?? c.key}
          fallbackDescription="Additional source data. The feed does not supply a verified definition for this field." />,
      }])),
    })
  }, [query.data?.columns, query.data?.rows, selectedView, groups])

  return (
    <>
      <StatScale adaptive />
      <FilterBar>
        <Field label="Projection provider">
          <Query query={systems} errorTitle="Couldn't load providers">
            {(data) => (
              <Select value={system} onValueChange={setSystem}>
                <SelectTrigger className="w-48" aria-label="Projection provider">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {data.systems.map((s) => <SelectItem key={s.key} value={s.key}>{s.label}</SelectItem>)}
                </SelectContent>
              </Select>
            )}
          </Query>
        </Field>
      </FilterBar>
      <FilterBar>
        <Field label="Table columns">
          <Segmented value={selectedView} onChange={setView} options={VIEWS} />
        </Field>
      </FilterBar>
      <Query query={query} errorTitle="Couldn't load player stats">
        {(data) => (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-2" role="status">
              <span className="rounded-md bg-primary/10 px-3 py-1.5 text-sm font-semibold text-primary">
                {data.seasons.length ? `${data.seasons.join(", ")} season projections` : "Projection season unavailable"}
              </span>
              <span className="text-sm text-muted-foreground">
                {provider}{(system === "steamerr" || system === "zipr") ? " · Rest of season" : ""}
                {data.refreshing && " · Updating stats…"}
              </span>
            </div>
            {selectedView === "extras" && <p className="mb-3 text-xs text-muted-foreground">Additional provider metrics and diagnostics. Definitions vary by provider; fields without verified definitions are flagged in their tooltips.</p>}
            {data.rows.length === 0 ? (
              <EmptyState title="No player stats available" description={`${provider} has no player projections available right now. Try another provider.`} />
            ) : (
              <DataTable
                key={`${kind}-${system}-${selectedView}`}
                initialSorting={[{ id: "Name", desc: false }]}
                columns={columns}
                data={data.rows}
                searchPlaceholder="Filter players or teams…"
                getRowId={(r, i) => String(r.IDfg ?? r.mlbam_id ?? i)}
                pageSize={100}
              />
            )}
          </>
        )}
      </Query>
    </>
  )
}
