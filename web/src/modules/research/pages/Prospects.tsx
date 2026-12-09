import { StatLabel } from "@/components/data/StatLabel"
import { GradeSourceSelect, GradeSourceStatus, useGradeSource, usePipelineGrades } from "../components/GradeSource"
import { withGradeSource, PIPELINE_TOOLS } from "../gradeSource"
import { useMemo } from "react"
import { Link, useLocation, useParams } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { columnsFromMeta } from "@/components/data/columns"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useProspects, type ProspectRow, type ProspectView } from "../api"
import { Field, FilterBar, SeasonSelect, Segmented } from "../components/controls"
import { Query } from "../components/Query"
import { ProspectReports } from "../components/ProspectReports"
import { useParam } from "../lib"

const VIEWS = {
  rankings: { title: "Prospect rankings", description: "Prospect rankings and grades from your selected scouting source." },
  stats: { title: "Prospect stats", description: "Minor-league season totals for players on the selected prospect board. All levels combined." },
  values: { title: "Projected values", description: "Future value, estimated arrival and current and future tool grades in separately sortable columns." },
  reports: { title: "Prospect research reports", description: "FanGraphs and MLB Pipeline scouting reports. Select a player report to read more." },
}

export default function Prospects() {
  const { view } = useParams()
  if (!view || !(view in VIEWS)) return <EmptyState title="Prospect view not found" description="Choose a view from Prospects in the sidebar." />
  return <ProspectViewPage view={view as ProspectView} />
}

function ProspectViewPage({ view }: { view: ProspectView }) {
  const [gradeSource] = useGradeSource()
  const location = useLocation()
  const [season, setSeason] = useParam("season", "")
  const [kindParam, setKind] = useParam("kind", "bat")
  const [team, setTeam] = useParam("team", "all")
  const kind = kindParam === "pit" ? "pit" : "bat"
  const query = useProspects(view, season ? Number(season) : undefined, kind)
  const pipeline = usePipelineGrades(query.data?.season, gradeSource === "pipeline")
  const rows = useMemo(() => query.data?.rows.filter((row) => team === "all" || row.Team === team)
    .map(row => view === "reports" ? row : withGradeSource(row, gradeSource, pipeline.data?.rows[row.prospect_id]?.player)) ?? [], [query.data, team, gradeSource, pipeline.data, view])
  const sourceColumns = useMemo(() => {
    const meta = query.data?.columns ?? []
    if (gradeSource === "fangraphs") return meta
    const selected = meta.filter(column => !column.key.endsWith("_current") && !["Raw_future", "Risk"].includes(column.key))
    return view === "values" ? [...selected, { key: kind === "bat" ? "Arm_future" : "SWP_future", label: kind === "bat" ? "Arm projected" : "Sweeper projected", format: "int" as const }] : selected
  }, [query.data, gradeSource, view, kind])
  const teams = useMemo(() => [...new Set(query.data?.rows.map((row) => row.Team).filter((t): t is string => !!t))].sort(), [query.data])
  const columns = useMemo(() => columnsFromMeta<ProspectRow>(sourceColumns.map((column) => {
    const labels: Record<string, string> = { overall_rank: "Rank", org_rank: "Org #", Name: "Player", Team: "Org", Level: "Lvl", StatsLevel: "Levels", FV: gradeSource === "pipeline" ? "MLB overall" : "FG FV" }
    const tools: Record<string, string> = { Hit: "Hit", Game: "Pwr", Raw: "Raw", Spd: "Spd", Fld: "Fld", FB: "FB", SL: "SL", CB: "CB", CH: "CH", SPL: "SPL", CT: "CT", CMD: "Cmd" }
    const [tool, period] = column.key.split("_")
    return { ...column, label: labels[column.key] ?? (tools[tool] && period ? `${tools[tool]} ${gradeSource === "pipeline" ? "Proj" : period === "current" ? "C" : "F"}` : column.label) }
  }), {
    overrides: { ...(gradeSource === "pipeline" ? Object.fromEntries(sourceColumns.filter(column => column.key === "FV" || column.key.endsWith("_future")).map(column => [column.key, {
      header: () => <StatLabel statKey={`pipeline.${column.key}`} label={column.key === "FV" ? "MLB overall" : `${PIPELINE_TOOLS[column.key.replace("_future", "")] ?? column.label} Proj`} fallbackDescription="MLB Pipeline projected scouting grade on the 20–80 scale. This provider does not publish a current/future split." />,
    }])) : {}), Age: { meta: { numeric: true, format: "dec1", label: "Age", className: "prospect-age" } } },
    renderCell: (value, _row, column) => {
      if ((column.key === "bowman_499_raw_median" || column.key === "bowman_499_psa9_median" || column.key === "bowman_499_psa10_median") && typeof value === "number") return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value)
      if (column.key === "bowman_499_as_of" && typeof value === "string") return <time dateTime={value} title={new Date(value).toLocaleString()}>{new Date(value).toLocaleDateString()}</time>
      return undefined
    },
    exclude: ["report"], links: { Name: (row) => `/research/prospects/players/${encodeURIComponent(row.prospect_id)}?season=${query.data?.season}&kind=${kind}` },
  }), [query.data, kind, gradeSource, sourceColumns])
  return <>
    <PageHeader {...VIEWS[view]} description={gradeSource === "pipeline" && view === "values" ? "MLB Pipeline overall and projected tool grades in separately sortable columns." : VIEWS[view].description} />
    <div className="mb-5 flex flex-wrap gap-2" aria-label="Prospect views">
      {Object.entries(VIEWS).map(([key, info]) => <Button key={key} asChild size="sm" className="rounded-full" variant={view === key ? "default" : "outline"}>
        <Link to={`/research/prospects/${key}${location.search}`} aria-current={view === key ? "page" : undefined}>{info.title.replace("Prospect ", "")}</Link>
      </Button>)}
    </div>
    <FilterBar>
      <GradeSourceSelect />
      <Field label="Board season"><SeasonSelect min={2020} value={season ? Number(season) : query.data?.season} onChange={(year) => setSeason(String(year))} /></Field>
      <Field label="Organization"><Select value={team} onValueChange={setTeam}>
        <SelectTrigger className="w-40" aria-label="Organization"><SelectValue /></SelectTrigger>
        <SelectContent><SelectItem value="all">All organizations</SelectItem>{teams.map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
      </Select></Field>
      <Field label="Player type"><Segmented value={kind} onChange={setKind} options={[{ value: "bat", label: "Hitters" }, { value: "pit", label: "Pitchers" } ]} /></Field>
    </FilterBar>
    {gradeSource === "pipeline" && <GradeSourceStatus query={pipeline} />}
    <Query query={query} errorTitle="Couldn't load prospects">{(data) => <>
      <div className="mb-4 rounded-xl border bg-card p-4 text-sm">
        <p><strong>{data.season} prospect board</strong> · {rows.length.toLocaleString()} players · <a href={data.source_url} target="_blank" rel="noreferrer" className="text-primary hover:underline">FanGraphs source ↗</a></p>
        {view !== "reports" && gradeSource === "fangraphs" && <p className="mt-1 text-muted-foreground">Future value (FV) uses the 20–80 scouting scale, including “+” grades. C = current grade; F = future grade. Each grade column sorts independently. These are not WAR or dollar projections. FanGraphs graduates are excluded; MLB call-ups who retain prospect eligibility remain.</p>}
        {gradeSource === "pipeline" && <p className="mt-1 text-muted-foreground">Players are selected from the FanGraphs board. Displayed rankings, overall grade, ETA and tool grades come from MLB Pipeline; unmatched players remain visible with missing values.</p>}
        {view === "rankings" && <p className="mt-2 text-muted-foreground">/499 median: matching 1st Bowman autograph refractor listings in USD, across all grades. Includes asking prices and current bids; excludes shipping and tax. These are not completed-sale prices. <Link className="text-primary hover:underline" to="/collectables/prospects">Run a Collectables scan to refresh →</Link></p>}
        {data.updated_at && <p className="mt-1 text-xs text-muted-foreground">Retrieved {new Date(data.updated_at).toLocaleString()}</p>}
      </div>
      {!rows.length ? <EmptyState title="No prospects found" description="Try another organization, season or stat type. Some prospects have no minor-league stats for this season." /> : view === "reports" ? <ProspectReports key={`${data.season}-${kind}-${team}`} rows={rows} season={data.season} kind={kind} /> : <>
        <p className="mb-3 text-xs text-muted-foreground">Select a prospect to open their stats, tool grades and FanGraphs scouting report.</p>
        <DataTable fitWidth key={`${view}-${data.season}-${kind}-${team}-${gradeSource}`} columns={columns} data={rows} pageSize={25} getRowId={(row) => row.prospect_id} searchPlaceholder="Search prospects, organizations or positions…" />

      </>}
    </>}</Query>
  </>
}
