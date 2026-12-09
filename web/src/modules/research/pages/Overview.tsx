import { ArrowLeftRight, ArrowRight, BarChart3, CalendarRange, Database, HardDrive, Radar, Shield, Users, type LucideIcon } from "lucide-react"
import { Link } from "react-router"
import { formatValue } from "@/components/data/columns"
import { ErrorState } from "@/components/data/ErrorState"
import { StatCard } from "@/components/data/StatCard"
import { PageHeader } from "@/components/layout/PageHeader"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { fmtInt } from "@/lib/utils"
import { useDataStatus, useLeaderboard, useSeasons, type Kind, type StatRow } from "../api"
import { PlayerSearchBox } from "../components/PlayerSearchBox"
import { fmtBytes, playerHref } from "../lib"
import { StatLabel } from "@/components/data/StatLabel"

const LINKS: { to: string; title: string; description: string; icon: LucideIcon }[] = [
  { to: "/research/compare", title: "Compare players", description: "Up to five players, season results, career totals, projections and WAR components.", icon: ArrowLeftRight },
  { to: "/research/leaderboards/batting", title: "Batting leaderboards", description: "Standard, advanced, batted ball, discipline, Statcast and value — 1871 to today.", icon: BarChart3 },
  { to: "/research/leaderboards/pitching", title: "Pitching leaderboards", description: "ERA to Stuff+, every qualified pitcher by season.", icon: BarChart3 },
  { to: "/research/teams", title: "Teams & standings", description: "Team batting and pitching, division standings since 1901.", icon: Shield },
  { to: "/research/statcast", title: "Statcast", description: "Expected stats, exit velocity, bat tracking and pitch data since 2015.", icon: Radar },
  { to: "/research/players", title: "Player search", description: "Career profiles, year-by-year stats, Statcast and projections.", icon: Users },
  { to: "/research/data", title: "Data store", description: "Coverage, freshness and background refresh jobs.", icon: Database },
]

export default function ResearchOverview() {
  const seasons = useSeasons()
  const status = useDataStatus()
  const fg = status.data?.datasets.filter((d) => d.source === "fangraphs" && (d.dataset === "batting" || d.dataset === "pitching"))
  const seasonFiles = fg?.reduce((n, d) => n + d.files, 0)
  const playerSeasons = fg?.reduce((n, d) => n + d.rows, 0)
  const season = seasons.data?.default

  return (
    <>
      <PageHeader title="Research" description="Player and team stats, leaderboards and Statcast data from 1871 to today." />

      <div className="mb-8 max-w-2xl">
        <PlayerSearchBox autoFocus />
      </div>

      {status.isError ? (
        <ErrorState error={status.error} title="Couldn't load data store status" onRetry={() => void status.refetch()} className="mb-8" />
      ) : (
        <div className="mb-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatCard
            label="Seasons"
            icon={CalendarRange}
            value={seasons.data ? `${seasons.data.first}–${seasons.data.last}` : <Skeleton className="h-8 w-28" />}
            hint={seasons.data ? `Statcast from ${seasons.data.statcast_first}` : undefined}
          />
          <StatCard
            label="Player-seasons stored"
            icon={Users}
            value={playerSeasons !== undefined ? fmtInt(playerSeasons) : <Skeleton className="h-8 w-24" />}
            hint={seasonFiles !== undefined ? `${fmtInt(seasonFiles)} FanGraphs season files` : undefined}
          />
          <StatCard
            label="Datasets"
            icon={Database}
            value={status.data ? fmtInt(status.data.datasets.length) : <Skeleton className="h-8 w-12" />}
            hint={status.data ? `${fmtInt(status.data.total_files)} files` : undefined}
          />
          <StatCard
            label="Store size"
            icon={HardDrive}
            value={status.data ? fmtBytes(status.data.total_bytes) : <Skeleton className="h-8 w-20" />}
            hint={
              status.data ? (
                <Link to="/research/data" className="hover:text-foreground hover:underline">
                  View store status →
                </Link>
              ) : undefined
            }
          />
        </div>
      )}

      <div className="mb-8 grid gap-4 lg:grid-cols-2">
        <TopFive kind="batting" season={season} />
        <TopFive kind="pitching" season={season} />
      </div>

      <h2 className="mb-3 text-sm font-semibold">Explore</h2>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {LINKS.map(({ to, title, description, icon: Icon }) => (
          <Link key={to} to={to} className="group">
            <Card className="h-full gap-1.5 px-4 py-4 transition-colors group-hover:bg-muted/50">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Icon className="size-4 text-primary" />
                {title}
                <ArrowRight className="ml-auto size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
              </div>
              <p className="text-xs text-muted-foreground">{description}</p>
            </Card>
          </Link>
        ))}
      </div>
    </>
  )
}

function TopFive({ kind, season }: { kind: Kind; season: number | undefined }) {
  // WAR is included in each row even when the selected group doesn't display it.
  const q = useLeaderboard(kind, { season, group: "advanced", limit: 5 })
  const label = kind === "batting" ? "batters" : "pitchers"
  const rows: StatRow[] = q.data?.rows ?? []
  const stats: [string, string, string][] =
    kind === "batting"
      ? [
          ["wRC+", "wRC+", "int"],
          ["OPS", "OPS", "rate"],
          ["WAR", "WAR", "dec1"],
        ]
      : [
          ["IP", "IP", "dec1"],
          ["ERA", "ERA", "dec2"],
          ["K%", "K%", "pct"],
          ["WAR", "WAR", "dec1"],
        ]
  return (
    <Card className="gap-0 py-0">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <div>
          <div className="text-sm font-medium">Top {label} by WAR</div>
          <div className="text-xs text-muted-foreground tabular">{q.data?.season ?? season ?? ""} · qualified</div>
        </div>
        <Link
          to={`/research/leaderboards/${kind}?group=advanced`}
          className="text-xs font-medium text-primary hover:underline"
        >
          Full leaderboard
        </Link>
      </div>
      {q.isError ? (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} className="m-3 w-auto" />
      ) : q.isPending ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-6 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <div className="px-4 py-8 text-center text-sm text-muted-foreground">No qualified {label} yet.</div>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted-foreground">
              <th className="w-8 py-2 pl-4 text-left font-medium">#</th>
              <th className="py-2 text-left font-medium">Player</th>
              {stats.map(([k, l]) => (
                <th key={k} className="px-2 py-2 text-right font-medium last:pr-4">
                  <StatLabel statKey={k} label={l} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const href = playerHref(r)
              return (
                <tr key={String(r.IDfg ?? i)} className="border-t">
                  <td className="py-1.5 pl-4 text-muted-foreground tabular">{i + 1}</td>
                  <td className="py-1.5">
                    {href ? (
                      <Link to={href} className="font-medium hover:text-primary hover:underline">
                        {String(r.Name)}
                      </Link>
                    ) : (
                      String(r.Name)
                    )}
                    <span className="ml-1.5 text-xs text-muted-foreground">{String(r.Team ?? "")}</span>
                  </td>
                  {stats.map(([k, , f]) => (
                    <td key={k} className="px-2 py-1.5 text-right tabular last:pr-4">
                      {formatValue(r[k], f)}
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </Card>
  )
}
