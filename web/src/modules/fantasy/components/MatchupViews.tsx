import { ChevronRight } from "lucide-react"
import { Link } from "react-router"
import { Card } from "@/components/ui/card"
import { cn } from "@/lib/utils"
import type { MatchupScore, MatchupStat } from "../api"
import { LOSE_TEXT, num, outcome, SCORING_ORDER, shortLeague, WIN_TEXT, type Outcome } from "../lib"
import { ScoringBadge, ToneBadge } from "./common"
import { StatLabel } from "@/components/data/StatLabel"

const fmtScore = (v: unknown, points: boolean) => {
  const n = num(v)
  return n === null ? "–" : points ? n.toFixed(1) : String(n)
}

export function OutcomeBadge({ o }: { o: Outcome }) {
  if (!o) return null
  return (
    <ToneBadge tone={o === "win" ? "good" : o === "loss" ? "bad" : "muted"}>
      {o === "win" ? "Winning" : o === "loss" ? "Losing" : "Tied"}
    </ToneBadge>
  )
}

const statClass = (w: MatchupStat["winning"], side: "me" | "them") =>
  w === side ? cn("font-semibold", WIN_TEXT) : w && w !== "tie" ? LOSE_TEXT : "text-muted-foreground"

/** Category scoreboard rows with a centre bar showing who leads each category. */
export function CategoryBoard({ stats, compact }: { stats: MatchupStat[]; compact?: boolean }) {
  return (
    <div className={cn("grid grid-cols-[1fr_auto_1fr] items-center gap-x-3", compact ? "gap-y-0.5" : "gap-y-1")}>
      {stats.map((s) => (
        <div key={s.stat_id} className="contents text-sm">
          <span className={cn("tabular text-right", statClass(s.winning, "me"))}>{s.mine || "–"}</span>
          <span
            className={cn(
              "min-w-12 rounded px-1.5 py-0.5 text-center text-[11px] font-medium",
              s.winning === "me" ? "bg-emerald-500/12 text-emerald-800 dark:text-emerald-300" : s.winning === "them" ? "bg-red-500/10 text-red-700 dark:text-red-300" : "bg-muted text-muted-foreground",
            )}
          >
            {s.name}
          </span>
          <span className={cn("tabular", statClass(s.winning, "them"))}>{s.theirs || "–"}</span>
        </div>
      ))}
    </div>
  )
}

export function MatchupTile({ m }: { m: MatchupScore }) {
  const o = outcome(m.my_points, m.opp_points)
  const points = m.scoring_method === "points"
  return (
    <Card className="gap-0 py-0">
      <div className="flex items-center gap-2 border-b px-4 py-2.5 text-xs text-muted-foreground">
        <span className="truncate font-medium text-foreground">{shortLeague(m.league)}</span>
        <ScoringBadge method={m.scoring_method} />
        <span className="tabular ml-auto shrink-0">
          Wk {m.week} · {m.start?.slice(5)} → {m.end?.slice(5)}
        </span>
      </div>
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-4 py-4">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold">{m.my_team}</div>
          <div className="text-xs text-muted-foreground">You</div>
        </div>
        <div className="text-center">
          <div className="tabular text-2xl font-semibold tracking-tight">
            <span className={cn(o === "win" && WIN_TEXT, o === "loss" && LOSE_TEXT)}>{fmtScore(m.my_points, points)}</span>
            <span className="mx-1.5 text-muted-foreground/50">–</span>
            <span className={cn(o === "loss" && WIN_TEXT, o === "win" && LOSE_TEXT)}>{fmtScore(m.opp_points, points)}</span>
          </div>
          <OutcomeBadge o={o} />
        </div>
        <div className="min-w-0 text-right">
          <div className="truncate text-sm font-semibold">{m.opponent}</div>
          <div className="text-xs text-muted-foreground">Opponent</div>
        </div>
      </div>
      {m.stats.length > 0 && (
        <div className="border-t px-4 py-3">
          <CategoryBoard stats={m.stats} compact />
        </div>
      )}
      <Link
        to={`/fantasy/leagues/${m.league_id}/matchup`}
        className="mt-auto flex items-center justify-end gap-0.5 border-t px-4 py-2 text-xs font-medium text-primary hover:bg-muted/50"
      >
        Matchup details <ChevronRight className="size-3.5" />
      </Link>
    </Card>
  )
}

function ScoringTable({ method, rows }: { method: string; rows: MatchupScore[] }) {
  const statNames = rows.find((m) => m.stats.length)?.stats.map((s) => s.name) ?? []
  const points = method === "points"
  return (
    <section className="space-y-2">
      <div className="flex items-center gap-2">
        <ScoringBadge method={method} />
        <span className="text-xs text-muted-foreground">
          {rows.length} {rows.length === 1 ? "league" : "leagues"}
        </span>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-xs text-muted-foreground">
            <tr className="border-b">
              <th className="sticky left-0 z-10 bg-muted px-3 py-2 text-left font-medium">League / team</th>
              <th className="px-3 py-2 text-center font-medium">{points ? "Score" : "W–L"}</th>
              <th className="px-3 py-2 text-left font-medium">Opponent</th>
              {statNames.map((n) => (
                <th key={n} className="px-2 py-2 text-center font-medium">
                  <StatLabel statKey={n} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => {
              const o = outcome(m.my_points, m.opp_points)
              const byName = new Map(m.stats.map((s) => [s.name, s]))
              return (
                <tr key={m.league_id} className="border-b last:border-0 hover:bg-muted/40">
                  <td className="sticky left-0 z-10 bg-background px-3 py-2 whitespace-nowrap">
                    <Link to={`/fantasy/leagues/${m.league_id}/matchup`} className="font-medium hover:underline">
                      {m.my_team}
                    </Link>
                    <div className="text-xs text-muted-foreground">{shortLeague(m.league)}</div>
                  </td>
                  <td className="px-3 py-2 text-center whitespace-nowrap">
                    <span className={cn("tabular font-semibold", o === "win" && WIN_TEXT, o === "loss" && LOSE_TEXT)}>
                      {fmtScore(m.my_points, points)}–{fmtScore(m.opp_points, points)}
                    </span>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap text-muted-foreground">{m.opponent}</td>
                  {statNames.map((n) => {
                    const s = byName.get(n)
                    return (
                      <td key={n} className="px-2 py-2 text-center whitespace-nowrap">
                        {s ? (
                          <span
                            className={cn(
                              "tabular inline-block rounded px-1.5 py-0.5 text-xs",
                              s.winning === "me" && "bg-emerald-500/12",
                              s.winning === "them" && "bg-red-500/10",
                            )}
                          >
                            <span className={statClass(s.winning, "me")}>{s.mine || "–"}</span>
                            <span className="mx-0.5 text-muted-foreground/50">/</span>
                            <span className={statClass(s.winning, "them")}>{s.theirs || "–"}</span>
                          </span>
                        ) : (
                          <span className="text-muted-foreground/50">—</span>
                        )}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export function MatchupTable({ matchups }: { matchups: MatchupScore[] }) {
  const groups = new Map<string, MatchupScore[]>()
  for (const m of matchups) groups.set(m.scoring_method || "other", [...(groups.get(m.scoring_method || "other") ?? []), m])
  const rank = (k: string) => (SCORING_ORDER.indexOf(k) + 1 || 99)
  return (
    <div className="space-y-6">
      {[...groups.entries()]
        .sort(([a], [b]) => rank(a) - rank(b))
        .map(([method, rows]) => (
          <ScoringTable key={method} method={method} rows={rows} />
        ))}
    </div>
  )
}
