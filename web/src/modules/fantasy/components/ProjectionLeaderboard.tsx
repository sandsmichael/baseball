import { useFantasyProjections } from "../api"
import { leaderboardColumns } from "@/modules/research/components/leaderboardColumns"
import { StatScale } from "@/modules/research/components/StatScale"
import { useMemo, useState } from "react"
import { columnsFromMeta } from "@/components/data/columns"
import { DataTable } from "@/components/data/DataTable"
import { StatLabel } from "@/components/data/StatLabel"
import { EmptyState } from "@/components/data/EmptyState"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useProjectionSystems, useSeasons, type StatRow } from "@/modules/research/api"
import { Field, FilterBar, SeasonSelect, Segmented } from "@/modules/research/components/controls"
import { Query } from "@/modules/research/components/Query"
import { DraftOrderTable } from "@/modules/research/components/DraftOrderTable"
import { playerHref, useParam } from "@/modules/research/lib"

const VIEWS = [
  { value: "fantasy", label: "Fantasy" },
  { value: "counting", label: "Counting stats" },
  { value: "rates", label: "Rates & value" },
  { value: "contributions", label: "Category contributions" },
  { value: "extras", label: "Provider extras" },
]
const IDENTITY = ["Name", "Team", "minpos"]
const GROUPS: Record<string, string[]> = {
  fantasy: ["h2h_rank", "h2h_value", "roto_rank", "roto_value", "points_rank", "points_value", "PA", "R", "HR", "RBI", "SB", "AVG", "ADP"],
  counting: ["G", "PA", "AB", "H", "1B", "2B", "3B", "HR", "R", "RBI", "BB", "IBB", "SO", "HBP", "SF", "SH", "GDP", "SB", "CS"],
  rates: ["AVG", "OBP", "SLG", "OPS", "BB%", "K%", "BB/K", "ISO", "BABIP", "wOBA", "wRC+", "WAR"],
  contributions: ["h2h_rank", "h2h_value", "roto_rank", "roto_value", "points_rank", "points_value", "percentile_R", "percentile_HR", "percentile_RBI", "percentile_SB", "percentile_AVG", "percentile_AVG_impact", "projected_points"],
}
const PITCHING_GROUPS: Record<string, string[]> = {
  fantasy: ["h2h_rank", "h2h_value", "roto_rank", "roto_value", "points_rank", "points_value", "IP", "W", "SV", "SO", "ERA", "WHIP", "ADP"],
  counting: ["G", "GS", "IP", "W", "L", "SV", "HLD", "SO", "H", "BB", "HBP", "ER"],
  rates: ["ERA", "WHIP", "FIP", "xFIP", "K/9", "BB/9", "HR/9", "K%", "BB%", "WAR"],
  contributions: ["h2h_rank", "h2h_value", "roto_rank", "roto_value", "points_rank", "points_value", "percentile_W", "percentile_SV", "percentile_SO", "percentile_ERA", "percentile_WHIP", "percentile_ERA_impact", "percentile_WHIP_impact", "projected_points"],
}
const ORGANIZED = new Set([...IDENTITY, ...Object.values(GROUPS).flat(), ...Object.values(PITCHING_GROUPS).flat()])
const isComponentPercentile = (key: string) => key.startsWith("percentile_") || key.startsWith("points_percentile_") || key.startsWith("z_") || key.startsWith("points_z_")

export function ProjectionLeaderboard({ kind = "bat", draft = false }: { kind?: "bat" | "pit"; draft?: boolean }) {
  const [system, setSystem] = useParam("system", "atc")
  const [method, setMethod] = useParam("valuation", draft ? "percentile" : "zscore")
  const zScores = !draft || method === "zscore"
  const groups = kind === "pit" ? PITCHING_GROUPS : GROUPS
  const scoreKey = zScores ? "roto_zscore" : "roto_value"
  const [view, setView] = useParam("projection_view", "fantasy")
  const [componentSetting, setComponentSetting] = useParam("component_percentiles", "off")
  const showComponents = componentSetting === "on"
  const [source, setSource] = useParam("projection_source", "projections")
  const [seasonParam, setSeason] = useParam("projection_season", "")
  const [currentYear] = useState(() => new Date().getFullYear())
  const seasons = useSeasons()
  const actual = source === "actual"
  const season = actual ? Number(seasonParam || seasons.data?.current || currentYear) : undefined
  const systems = useProjectionSystems()
  const query = useFantasyProjections(kind, system, season)
  const provider = systems.data?.systems.find((s) => s.key === system)?.label ?? system
  const poolLabel = actual ? `${season} season` : provider
  const selectedView = VIEWS.some((v) => v.value === view) ? view : "fantasy"
  const columns = useMemo(() => {
    const available = query.data?.columns ?? []
    const keys = [...new Set([...IDENTITY, ...(selectedView === "extras"
      ? available.map((c) => c.key).filter((k) => !ORGANIZED.has(k) && !isComponentPercentile(k) && !k.endsWith("_zscore") && !k.endsWith("_z_rank"))
      : groups[selectedView].map((key) => zScores ? key.replace(/_value$/, "_zscore").replace(/_rank$/, "_z_rank").replace(/^percentile_/, "z_") : key)), ...(showComponents ? available.map((c) => c.key).filter((key) => zScores ? key.startsWith("z_") || key.startsWith("points_z_") : key.startsWith("percentile_") || key.startsWith("points_percentile_")) : [])])]
    const meta = leaderboardColumns(keys.flatMap((key) => available.filter((c) => c.key === key)))
    return columnsFromMeta<StatRow>(meta, {
      heatmapRows: query.data?.rows,
      links: { Name: playerHref }, sticky: ["Name"],
      overrides: Object.fromEntries(meta.map((c) => [c.key, {
        ...(c.key.endsWith("_rank") ? { sortDescFirst: false } : {}),
        header: () => <StatLabel statKey={c.key} label={c.label ?? c.key}
          fallbackDescription={c.key.includes("_z") || c.key.startsWith("z_")
            ? "Standardized value relative to the complete scoring pool. Category totals sum component z-scores; points standardizes the weighted points total. Higher is better; ties share ranks."
            : c.key.startsWith("percentile_")
            ? "Category percentile within the complete scoring pool. Higher is better; pitcher ERA and WHIP are reversed and Roto impact is weighted by innings."
            : c.key.startsWith("points_percentile_")
            ? `${c.key.slice("points_percentile_".length)} ranked 0–100 among the selected top-500 players with complete points inputs. Ties share percentile ranks. Points value ranks the weighted total; it does not average these component percentiles.`
            : "Additional source data. The feed does not supply a verified definition for this field; it is not used in the calculated fantasy values."} />,
      }])),
    })
  }, [query.data?.columns, query.data?.rows, selectedView, showComponents, zScores, groups])

  return (
    <>
      <StatScale adaptive />
      <FilterBar>
        <Field label="Data source">
          <Segmented value={actual ? "actual" : "projections"} onChange={setSource}
            options={[{ value: "projections", label: "Projections" }, { value: "actual", label: "Actual season" }]} />
        </Field>
        {actual ? <Field label="Season">
          <SeasonSelect value={season} onChange={(value) => setSeason(String(value))} />
        </Field> : <Field label="Projection provider">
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
        </Field>}
      </FilterBar>
      <FilterBar>
        {draft && <Field label="Value method">
          <Segmented value={zScores ? "zscore" : "percentile"} onChange={setMethod}
            options={[{ value: "percentile", label: "Percentiles" }, { value: "zscore", label: "Z-scores" }]} />
        </Field>}
        <Field label="Table columns">
          <Segmented value={selectedView} onChange={setView} options={VIEWS} />
        </Field>
        <label className="flex h-8 cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={showComponents}
            onChange={(event) => setComponentSetting(event.target.checked ? "on" : "off")}
            className="size-4 accent-primary" aria-describedby={showComponents ? "score-component-help" : undefined} />
          Show score components
        </label>
      </FilterBar>
      <p className="mb-4 text-sm text-muted-foreground">
        Values use {zScores ? "z-scores" : "percentiles"} within the top 500 {kind === "bat" ? "hitters" : "pitchers"} by WAR (or PA/IP when unavailable).
        Higher values are better. {zScores ? "Category values sum standardized contributions (zero is average)." : "Category values average percentiles on a 0–100 scale."}
        H2H uses raw rates; Roto weights {kind === "bat" ? "AVG by at-bats" : "ERA and WHIP by innings, with lower rates scoring higher"}.
        Points uses the {zScores ? "z-score" : "percentile"} of the weighted points total. Missing inputs show a dash.
      </p>
      {showComponents && <p id="score-component-help" className="mb-3 text-xs text-muted-foreground">
        Components use the complete category or points pool. {zScores ? "Each z-score measures standard deviations from its pool mean." : "Each percentile measures relative rank within its pool."}
        Changing this view or filtering does not recalculate the pool.
      </p>}
      <Query query={query} errorTitle="Couldn't load player stats">
        {(data) => (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-2" role="status">
              <span className="rounded-md bg-primary/10 px-3 py-1.5 text-sm font-semibold text-primary">
                {data.seasons.length ? `${data.seasons.join(", ")} ${actual ? "actual results" : "season projections"}` : "Projection season unavailable"}
              </span>
              <span className="text-sm text-muted-foreground">
                {actual ? "FanGraphs season stats" : provider}{!actual && (system === "steamerr" || system === "zipr") ? " · Rest of season" : ""}
                {data.refreshing && " · Updating stats…"}
              </span>
            </div>
            {data.valuation && <p className="mb-3 text-xs text-muted-foreground">
              Compared within {poolLabel}’s top 500: {data.valuation.category_players} complete category records · {data.valuation.points_players} complete points records.
              Ties share ranks; missing inputs show a dash. Scores compare player stats, not matchup win probabilities.
            </p>}
            {selectedView === "extras" && <p className="mb-3 text-xs text-muted-foreground">Additional provider metrics and diagnostics. Definitions vary by provider; fields without verified definitions are flagged in their tooltips.</p>}
            {data.rows.length === 0 ? (
              <EmptyState title="No player stats available" description={actual ? `No player stats are available for ${season}. Try another season.` : `${provider} has no player projections available right now. Try another provider.`} />
            ) : draft ? (
              <DraftOrderTable key={`${kind}-${system}-${season}-${data.seasons.join(",")}`} rows={data.rows} columns={columns} score={scoreKey}
                storageKey={`baseball:draft-order:v1:${kind}:${actual ? `season:${season}` : `projections:${system}:${data.seasons.join(",")}`}`} />
            ) : (
              <DataTable
                key={`${kind}-${system}-${season}-${selectedView}-${zScores ? "zscore" : "percentile"}`}
                initialSorting={[{ id: selectedView === "fantasy" || selectedView === "contributions" ? scoreKey : "Name", desc: selectedView === "fantasy" || selectedView === "contributions" }]}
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
