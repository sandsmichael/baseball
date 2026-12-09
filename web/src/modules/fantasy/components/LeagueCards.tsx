import { ChevronRight, Swords } from "lucide-react"
import { Link } from "react-router"
import { Skeleton } from "@/components/ui/skeleton"
import { cn, fmtRate } from "@/lib/utils"
import { useAllStandings, useMatchupScores, type League, type MatchupScore, type StandingRow } from "../api"
import { LOSE_TEXT, outcome, shortLeague, WIN_TEXT, num } from "../lib"
import { ScoringBadge } from "./common"

function MatchupLine({ m }: { m: MatchupScore }) {
  const o = outcome(m.my_points, m.opp_points)
  const pts = m.scoring_method === "points"
  const fmt = (v: unknown) => {
    const n = num(v)
    return n === null ? "–" : pts ? n.toFixed(1) : String(n)
  }
  return (
    <div className="flex items-center gap-1.5 text-xs">
      <Swords className="size-3.5 shrink-0 text-muted-foreground" />
      <span className="truncate text-muted-foreground">vs {m.opponent}</span>
      <span
        className={cn(
          "tabular ml-auto shrink-0 font-semibold",
          o === "win" && WIN_TEXT,
          o === "loss" && LOSE_TEXT,
        )}
      >
        {fmt(m.my_points)}–{fmt(m.opp_points)}
      </span>
    </div>
  )
}

function LeagueCard({ league, standing, standingLoading, matchup }: {
  league: League
  standing?: StandingRow
  standingLoading: boolean
  matchup?: MatchupScore
}) {
  return (
    <Link
      to={`/fantasy/leagues/${league.league_id}`}
      className="group flex flex-col gap-3 rounded-xl bg-card p-4 ring-1 ring-foreground/10 transition-all hover:shadow-sm hover:ring-primary/40"
    >
      <div className="flex items-start justify-between gap-2">
        <ScoringBadge method={league.scoring_method} />
        {standing ? (
          <span className="tabular text-xs text-muted-foreground">
            <span className="text-lg font-semibold text-foreground">#{standing.rank}</span> / {league.num_teams}
          </span>
        ) : standingLoading ? (
          <Skeleton className="h-6 w-12" />
        ) : (
          <span className="text-xs text-muted-foreground">{league.num_teams} teams</span>
        )}
      </div>
      <div className="min-w-0">
        <div className="truncate font-semibold leading-snug">{league.team_name}</div>
        <div className="truncate text-xs text-muted-foreground">{shortLeague(league.name)}</div>
      </div>
      <div className="mt-auto space-y-1.5 border-t pt-2.5">
        <div className="flex items-center justify-between text-xs">
          <span className="text-muted-foreground">Record</span>
          {standing ? (
            <span className="tabular font-medium">
              {standing.wins}-{standing.losses}
              {standing.ties ? `-${standing.ties}` : ""}
              <span className="ml-1.5 text-muted-foreground">{fmtRate(standing.pct)}</span>
            </span>
          ) : standingLoading ? (
            <Skeleton className="h-4 w-16" />
          ) : (
            <span className="text-muted-foreground">—</span>
          )}
        </div>
        {matchup && <MatchupLine m={matchup} />}
      </div>
      <span className="flex items-center gap-0.5 text-xs font-medium text-primary opacity-80 group-hover:opacity-100">
        Manage <ChevronRight className="size-3.5" />
      </span>
    </Link>
  )
}

/** League summary cards with rank / record (from standings) and this week's score. */
export function LeagueCards({ leagues, className }: { leagues: League[]; className?: string }) {
  const standings = useAllStandings(leagues)
  const matchups = useMatchupScores().data?.matchups ?? []
  return (
    <div className={cn("grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5", className)}>
      {leagues.map((l, i) => {
        const s = standings[i]
        return (
          <LeagueCard
            key={l.league_id}
            league={l}
            standing={s?.data?.standings.find((r) => r.team === l.team_name)}
            standingLoading={!!s?.isPending}
            matchup={matchups.find((m) => m.league_id === l.league_id)}
          />
        )
      })}
    </div>
  )
}

export function LeagueCardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} className="h-44 rounded-xl" />
      ))}
    </div>
  )
}
