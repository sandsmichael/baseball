import { Swords } from "lucide-react"
import { useParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { cn } from "@/lib/utils"
import { useMatchup, useMatchupScores, useOpponentRoster, useRoster, type Matchup } from "../../api"
import { CacheStatus, QueryView, SectionCard } from "../../components/common"
import { CategoryBoard, OutcomeBadge } from "../../components/MatchupViews"
import { RosterTable } from "../../components/RosterTable"
import { LOSE_TEXT, num, outcome, WIN_TEXT } from "../../lib"

export default function LeagueMatchup() {
  const { leagueId = "" } = useParams()
  const q = useMatchup(leagueId)
  const opp = useOpponentRoster(leagueId)
  const mine = useRoster(leagueId)
  const score = useMatchupScores().data?.matchups.find((m) => m.league_id === leagueId)

  return (
    <QueryView
      query={q}
      loading={<LoadingState label="Loading matchup…" />}
      isEmpty={(d) => !("week" in d.matchup) || !d.matchup.week}
      empty={<EmptyState icon={Swords} title="No active matchup" description="There's no head-to-head matchup this week (off week, playoffs or a roto league)." />}
    >
      {(d) => {
        const m = d.matchup as Matchup
        const o = score ? outcome(score.my_points, score.opp_points) : null
        const points = score?.scoring_method === "points"
        const fmt = (v: unknown) => {
          const n = num(v)
          return n === null ? "–" : points ? n.toFixed(1) : String(n)
        }
        return (
          <div className="space-y-4">
            <div className="rounded-xl border bg-card p-4">
              <div className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
                <span className="font-medium text-foreground">Week {m.week}</span>
                <span className="tabular">
                  {m.start} → {m.end}
                </span>
                <CacheStatus query={q} className="ml-auto" />
              </div>
              <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-4">
                <div className="min-w-0">
                  <div className="truncate text-lg font-semibold">{m.you}</div>
                  <div className="text-xs text-muted-foreground">You</div>
                </div>
                <div className="text-center">
                  {score ? (
                    <>
                      <div className="tabular text-3xl font-semibold tracking-tight">
                        <span className={cn(o === "win" && WIN_TEXT, o === "loss" && LOSE_TEXT)}>{fmt(score.my_points)}</span>
                        <span className="mx-2 text-muted-foreground/50">–</span>
                        <span className={cn(o === "loss" && WIN_TEXT, o === "win" && LOSE_TEXT)}>{fmt(score.opp_points)}</span>
                      </div>
                      <OutcomeBadge o={o} />
                    </>
                  ) : (
                    <span className="text-sm text-muted-foreground">vs</span>
                  )}
                </div>
                <div className="min-w-0 text-right">
                  <div className="truncate text-lg font-semibold">{m.opponent}</div>
                  <div className="text-xs text-muted-foreground">Opponent</div>
                </div>
              </div>
              {score && score.stats.length > 0 && (
                <div className="mx-auto mt-4 max-w-md border-t pt-4">
                  <CategoryBoard stats={score.stats} />
                </div>
              )}
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <SectionCard title={m.you} description="Your roster" actions={<CacheStatus query={mine} />} bodyClassName="p-0">
                <QueryView query={mine} isEmpty={(r) => r.roster.length === 0} empty={<p className="p-4 text-sm text-muted-foreground">No roster.</p>}>
                  {(r) => <RosterTable players={r.roster} className="rounded-none border-0" />}
                </QueryView>
              </SectionCard>
              <SectionCard title={m.opponent} description="Opponent roster" actions={<CacheStatus query={opp} />} bodyClassName="p-0">
                <QueryView query={opp} isEmpty={(r) => r.roster.length === 0} empty={<p className="p-4 text-sm text-muted-foreground">No opponent roster available.</p>}>
                  {(r) => <RosterTable players={r.roster} className="rounded-none border-0" />}
                </QueryView>
              </SectionCard>
            </div>
          </div>
        )
      }}
    </QueryView>
  )
}
