import { PitchArsenal } from "./PitchArsenal"
import { leaderboardColumns } from "./leaderboardColumns"
import { StatScale } from "./StatScale"
import { useMemo } from "react"
import { columnsFromMeta } from "@/components/data/columns"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { STAT_GROUPS, useLeaderboard, useSeasons, type Kind, type StatGroup, type StatRow } from "../api"
import { playerHref, useParam } from "../lib"
import { CommitNumberInput, Field, FilterBar, SeasonSelect, Segmented } from "./controls"
import { Query } from "./Query"
import { ProjectionLeaderboard } from "./ProjectionLeaderboard"

export function LeaderboardView({ kind }: { kind: Kind }) {
  const [group, setGroup] = useParam("group", "standard")
  const projection = group === "projections"
  const arsenal = kind === "pitching" && group === "arsenal"
  const options = [...STAT_GROUPS, ...(kind === "pitching" ? [{ value: "velocity", label: "Velocity" }, { value: "pitch_quality", label: "Pitch quality" }, { value: "arsenal", label: "Pitch arsenal" }] : []), { value: "projections", label: "Projections" }]

  return (
    <>
      <FilterBar>
        <Field label="Stat group" className="max-w-full">
          <Segmented value={group} onChange={setGroup} options={options} />
        </Field>
      </FilterBar>
      {!projection && !arsenal && <StatScale adaptive />}
      {arsenal ? <PitchArsenal /> : projection ? <ProjectionLeaderboard kind={kind === "batting" ? "bat" : "pit"} /> : <SeasonLeaderboard kind={kind} />}
    </>
  )
}

function SeasonLeaderboard({ kind }: { kind: Kind }) {
  const seasons = useSeasons()
  const [seasonParam, setSeason] = useParam("season", "")
  const [group] = useParam("group", "standard")
  const [minParam, setMin] = useParam("min", "")
  const season = seasonParam ? Number(seasonParam) : undefined
  const min = minParam === "" ? null : Number(minParam)
  const query = useLeaderboard(kind, { season, group: group as StatGroup, min })
  const shownSeason = season ?? query.data?.season ?? seasons.data?.default
  const applied = kind === "batting" ? query.data?.min_pa : query.data?.min_ip
  const unit = kind === "batting" ? "PA" : "IP"

  const columns = useMemo(
    () =>
      columnsFromMeta<StatRow>(leaderboardColumns(query.data?.columns ?? []), {
        heatmapRows: query.data?.rows,
        links: { Name: playerHref },
        sticky: ["Name"],
      }),
    [query.data?.columns, query.data?.rows],
  )

  return (
    <>
      <FilterBar>
        <Field label="Season">
          <SeasonSelect value={shownSeason} onChange={(s) => setSeason(String(s))} />
        </Field>
        <Field label={`Min ${unit}`}>
          <CommitNumberInput
            value={min}
            onCommit={(v) => setMin(v === null ? null : String(v))}
            placeholder={applied != null ? `${applied} (qual.)` : "qualified"}
            ariaLabel={`Minimum ${unit}`}
            className="w-32"
          />
        </Field>
      </FilterBar>

      {kind === "pitching" && group === "velocity" && <p className="mb-3 text-xs text-muted-foreground">FanGraphs average pitch speeds in mph. FB = fastball, SL = slider, CT = cutter, CB = curveball, CH = changeup, SF = splitter, KN = knuckleball. Use Pitch arsenal for Statcast pitch classifications and usage.</p>}
      {kind === "pitching" && group === "pitch_quality" && <p className="mb-3 text-xs text-muted-foreground">FanGraphs Stuff+, Location+ and Pitching+, overall and by pitch. Missing provider values show a dash.</p>}
      <Query query={query} errorTitle="Couldn't load leaderboard">
        {(data) =>
          data.rows.length === 0 ? (
            <EmptyState
              title="No qualified players"
              description={`No ${kind === "batting" ? "batters" : "pitchers"} meet the ${unit} minimum for ${data.season}. Try lowering it.`}
            />
          ) : (
            <DataTable
              key={`${kind}-${data.group}`}
              columns={columns}
              data={data.rows}
              searchPlaceholder="Filter players or teams…"
              getRowId={(r, i) => String(r.IDfg ?? i)}
              pageSize={100}
              toolbar={
                <span className="text-xs text-muted-foreground tabular">
                  {data.season} · {unit} ≥ {applied ?? 0}
                  {data.refreshing && <span role="status"> · Updating stats…</span>}
                </span>
              }
            />
          )
        }
      </Query>
    </>
  )
}
