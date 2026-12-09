import { useQuery } from "@tanstack/react-query"
import { PageHeader } from "@/components/layout/PageHeader"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { columnsFromMeta, formatValue } from "@/components/data/columns"
import { StatLabel } from "@/components/data/StatLabel"
import { api } from "@/lib/api"
import { STAT_GROUPS, useProjectionSystems, useSeasons } from "../api"
import { CommitNumberInput, Field, FilterBar, SeasonSelect, Segmented } from "../components/controls"
import { Query } from "../components/Query"
import { useParam } from "../lib"

type Distribution = Record<string, unknown> & { stat: string; label: string; format: string; count: number }
type Response = { rows: Distribution[]; population: number; season?: number; seasons?: number[]; min_pa?: number; min_ip?: number; refreshing: boolean }
const summaries = [
  { key: "p10", label: "10th %ile" }, { key: "p25", label: "25th %ile" },
  { key: "median", label: "Median" }, { key: "p75", label: "75th %ile" },
  { key: "p90", label: "90th %ile" }, { key: "mean", label: "Mean" },
]
const columns = columnsFromMeta<Distribution>([
  { key: "label", label: "Stat", format: "str" }, { key: "count", label: "Players", format: "int" },
  ...summaries.map((column) => ({ ...column, format: "dec2" })),
], {
  sticky: ["label"],
  overrides: { label: { cell: ({ row }) => <StatLabel statKey={row.original.stat} label={row.original.label} /> } },
  renderCell: (value, row, column) => summaries.some((summary) => summary.key === column.key) ? formatValue(value, row.format) : undefined,
// These are raw stat values, so percentile-rank heatmaps do not apply.
}).map((column) => ({ ...column, meta: { ...column.meta, cellStyle: undefined } }))

export default function Percentiles() {
  const [kindParam, setKind] = useParam("kind", "batting")
  const kind = kindParam === "pitching" ? "pitching" : "batting"
  const [groupParam, setGroup] = useParam("group", "standard")
  const options = [...STAT_GROUPS, { value: "projections", label: "Projections" }]
  const group = options.some((option) => option.value === groupParam) ? groupParam : "standard"
  const projection = group === "projections"
  const [seasonParam, setSeason] = useParam("season", "")
  const [system, setSystem] = useParam("system", "atc")
  const unit = kind === "batting" ? "PA" : "IP"
  const [minParam, setMin] = useParam(`${projection ? "projected_" : ""}min_${unit.toLowerCase()}`, "")
  const min = minParam === "" ? null : Number(minParam)
  const seasons = useSeasons()
  const systems = useProjectionSystems()
  const season = seasonParam ? Number(seasonParam) : seasons.data?.default
  const query = useQuery({
    queryKey: ["research", "percentiles", kind, group, projection ? system : season, min],
    queryFn: ({ signal }) => api.get<Response>(`/research/percentiles/${kind}`, {
      group, season: projection ? undefined : season, system: projection ? system : undefined,
      [kind === "batting" ? "min_pa" : "min_ip"]: min,
    }, { signal }),
    enabled: projection || season !== undefined || seasons.isError,
    refetchInterval: (query) => query.state.data?.refreshing ? 2000 : false,
  })
  const applied = kind === "batting" ? query.data?.min_pa : query.data?.min_ip
  return <>
    <PageHeader title="Percentiles" description="League-wide player distributions for every leaderboard stat group." />
    <FilterBar>
      <Field label="Player type"><Segmented value={kind} onChange={setKind} options={[{ value: "batting", label: "Batting" }, { value: "pitching", label: "Pitching" }]} /></Field>
      <Field label="Stat group" className="max-w-full"><Segmented value={group} onChange={setGroup} options={options} /></Field>
    </FilterBar>
    <FilterBar>
      {projection ? <Field label="Projection provider">
        <Query query={systems} errorTitle="Couldn’t load providers">{({ systems }) => <select aria-label="Projection provider" className="h-9 rounded-md border bg-background px-3 text-sm" value={system} onChange={(event) => setSystem(event.target.value)}>
          {systems.map((provider) => <option key={provider.key} value={provider.key}>{provider.label}</option>)}
        </select>}</Query>
      </Field> : <Field label="Season"><SeasonSelect value={season ?? query.data?.season} onChange={(value) => setSeason(String(value))} /></Field>}
      <Field label={`Min ${unit}`}><CommitNumberInput key={`${kind}-${projection}`} value={min} onCommit={(value) => setMin(value === null ? null : String(value))}
        placeholder={applied != null ? String(applied) : projection ? "0" : "qualified"} ariaLabel={`Minimum ${unit}`} className="w-32" /></Field>
    </FilterBar>
    <p className="mb-4 max-w-4xl text-sm text-muted-foreground">Each player counts equally. Percentiles use linear interpolation from low to high stat values; higher isn’t always better (for example, ERA). Mean is the average player value, not a PA/IP-weighted league rate. Missing values are excluded separately for each stat; Players shows its sample size.</p>
    <Query query={query} errorTitle="Couldn’t load percentiles">{(data) => <>
      <p className="mb-3 text-sm text-muted-foreground" role="status">
        {projection ? `${data.seasons?.length ? data.seasons.join(", ") : "Season unavailable"} projections` : data.season}
        {projection && ` · ${systems.data?.systems.find((provider) => provider.key === system)?.label ?? system}`}
        {` · ${data.population} players · ${unit} ≥ ${kind === "batting" ? data.min_pa : data.min_ip}`}
        {data.refreshing && " · Updating stats…"}
      </p>
      {data.population === 0 ? <EmptyState title="No qualifying players" description={`Try lowering the minimum ${unit}${projection ? " or choosing another provider" : " or choosing another season"}.`} />
        : data.rows.length === 0 ? <EmptyState title="No stats available" description="This stat group has no data for the selected population. Try another group or season." />
        : <DataTable key={`${kind}-${group}`} columns={columns} data={data.rows} pageSize={0} getRowId={(row) => row.stat} searchPlaceholder="Find a stat…" />}
    </>}</Query>
  </>
}
