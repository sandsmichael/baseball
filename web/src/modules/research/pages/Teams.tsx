import { Trophy } from "lucide-react"
import { useMemo } from "react"
import { columnsFromMeta, formatValue } from "@/components/data/columns"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { PageHeader } from "@/components/layout/PageHeader"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"
import {
  STAT_GROUPS,
  useSeasons,
  useStandings,
  useTeams,
  type Kind,
  type StandingsTable,
  type StatGroup,
  type StatRow,
} from "../api"
import { Field, FilterBar, SeasonSelect, Segmented } from "../components/controls"
import { Query } from "../components/Query"
import { num, useParam } from "../lib"
import { StatLabel } from "@/components/data/StatLabel"

const STANDINGS_FIRST = 1901

export default function Teams() {
  const seasons = useSeasons()
  const [seasonParam, setSeason] = useParam("season", "")
  const [kind, setKind] = useParam("kind", "batting")
  const [group, setGroup] = useParam("group", "standard")
  const season = seasonParam ? Number(seasonParam) : undefined
  const teams = useTeams(season, kind as Kind, group as StatGroup)
  const shownSeason = season ?? teams.data?.season ?? seasons.data?.default
  const standings = useStandings(shownSeason, shownSeason !== undefined && shownSeason >= STANDINGS_FIRST)

  const columns = useMemo(
    () => columnsFromMeta<StatRow>(teams.data?.columns ?? [], { sticky: ["Team"] }),
    [teams.data?.columns],
  )

  return (
    <>
      <PageHeader title="Teams" description="Team batting and pitching leaderboards and final standings by season." />
      <FilterBar>
        <Field label="Season">
          <SeasonSelect value={shownSeason} onChange={(s) => setSeason(String(s))} />
        </Field>
        <Field label="Side">
          <Segmented
            value={kind as Kind}
            onChange={setKind}
            options={[
              { value: "batting", label: "Batting" },
              { value: "pitching", label: "Pitching" },
            ]}
          />
        </Field>
        <Field label="Stat group" className="max-w-full">
          <Segmented value={group as StatGroup} onChange={setGroup} options={STAT_GROUPS} />
        </Field>
      </FilterBar>

      <section className="mb-8">
        <Query query={teams} errorTitle="Couldn't load team stats" loading={<LoadingState variant="table" count={12} />}>
          {(data) =>
            data.rows.length === 0 ? (
              <EmptyState title="No team stats" description={`No ${kind} data for ${data.season}.`} />
            ) : (
              <DataTable
                key={`${data.kind}-${data.group}`}
                columns={columns}
                data={data.rows}
                pageSize={0}
                maxHeight="none"
                searchPlaceholder="Filter teams…"
                getRowId={(r, i) => String(r.teamid ?? i)}
              />
            )
          }
        </Query>
      </section>

      <section>
        <div className="mb-3 flex items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold tracking-tight">Standings</h2>
          {shownSeason && <span className="text-xs text-muted-foreground tabular">{shownSeason} regular season</span>}
        </div>
        {shownSeason !== undefined && shownSeason < STANDINGS_FIRST ? (
          <EmptyState icon={Trophy} title="No standings" description="Standings are available from 1901 onward." />
        ) : (
          <Query
            query={standings}
            errorTitle="Couldn't load standings"
            loading={
              <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
                {Array.from({ length: 6 }, (_, i) => (
                  <Skeleton key={i} className="h-52 rounded-xl" />
                ))}
              </div>
            }
          >
            {(data) => <StandingsGrid data={data} />}
          </Query>
        )}
      </section>
    </>
  )
}

function StandingsGrid({ data }: { data: StandingsTable }) {
  const divisions = useMemo(() => {
    const map = new Map<string, { league: string; rows: StatRow[] }>()
    for (const r of data.rows) {
      const key = String(r.division ?? r.league ?? "MLB")
      if (!map.has(key)) map.set(key, { league: String(r.league ?? ""), rows: [] })
      map.get(key)!.rows.push(r)
    }
    const order = (d: string) => ["East", "Central", "West"].findIndex((x) => d.endsWith(x))
    return [...map.entries()].sort(
      ([a, x], [b, y]) => x.league.localeCompare(y.league) || order(a) - order(b),
    )
  }, [data.rows])

  if (divisions.length === 0)
    return <EmptyState icon={Trophy} title="No standings" description={`No standings for ${data.season}.`} />

  const cols = data.columns.filter((c) => !["team", "abbrev", "clinched"].includes(c.key))

  return (
    <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
      {divisions.map(([division, { league, rows }]) => (
        <Card key={division} className="gap-0 overflow-hidden py-0">
          <div className="border-b bg-muted/50 px-3 py-2">
            <div className="text-sm font-semibold">{division.replace(`${league} `, "") || division}</div>
            {division !== league && <div className="text-xs text-muted-foreground">{league}</div>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-xs text-muted-foreground">
                  <th className="px-3 py-1.5 text-left font-medium">Team</th>
                  {cols.map((c) => (
                    <th key={c.key} className="px-2 py-1.5 text-right font-medium whitespace-nowrap">
                      <StatLabel statKey={`standings.${c.key}`} label={c.label ?? c.key} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const diff = num(r.run_diff)
                  return (
                    <tr key={String(r.team_id ?? r.team)} className="border-b last:border-0 hover:bg-muted/40">
                      <td className="px-3 py-1.5 whitespace-nowrap">
                        {r.clinched ? (
                          <span
                            className="mr-1 text-xs font-semibold text-emerald-700 dark:text-emerald-400"
                            title="Clinched"
                          >
                            {String(r.clinched)}–
                          </span>
                        ) : null}
                        <span className="font-medium">{String(r.team ?? r.abbrev)}</span>
                      </td>
                      {cols.map((c) => (
                        <td
                          key={c.key}
                          className={cn(
                            "px-2 py-1.5 text-right whitespace-nowrap tabular",
                            c.key === "run_diff" &&
                              diff !== null &&
                              (diff > 0
                                ? "text-emerald-700 dark:text-emerald-400"
                                : diff < 0
                                  ? "text-red-700 dark:text-red-400"
                                  : ""),
                          )}
                        >
                          {c.key === "run_diff" && diff !== null && diff > 0 ? "+" : ""}
                          {formatValue(r[c.key], c.format)}
                        </td>
                      ))}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      ))}
    </div>
  )
}
