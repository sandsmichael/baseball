import { Medal } from "lucide-react"
import { useParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { cn, fmtRate } from "@/lib/utils"
import { useLeagueLookup, useStandings } from "../../api"
import { CacheStatus, QueryView } from "../../components/common"
import { StatLabel } from "@/components/data/StatLabel"

export default function LeagueStandings() {
  const { leagueId = "" } = useParams()
  const q = useStandings(leagueId)
  const me = useLeagueLookup().byId(leagueId)?.team_name
  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <CacheStatus query={q} />
      </div>
      <QueryView query={q} isEmpty={(d) => d.standings.length === 0} empty={<EmptyState icon={Medal} title="No standings yet" />}>
        {({ standings }) => {
          const maxPct = Math.max(...standings.map((s) => s.pct), 0.001)
          return (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-sm">
                <thead className="bg-muted text-xs text-muted-foreground">
                  <tr className="border-b">
                    <th className="w-10 px-3 py-2 text-left font-medium">#</th>
                    <th className="px-2 py-2 text-left font-medium">Team</th>
                    <th className="px-2 py-2 text-right font-medium"><StatLabel statKey="standings.W" label="W" /></th>
                    <th className="px-2 py-2 text-right font-medium"><StatLabel statKey="standings.L" label="L" /></th>
                    <th className="px-2 py-2 text-right font-medium"><StatLabel statKey="standings.T" label="T" /></th>
                    <th className="px-2 py-2 text-right font-medium"><StatLabel statKey="standings.Pct" label="Pct" /></th>
                    <th className="hidden w-48 px-2 py-2 sm:table-cell" />
                    <th className="px-3 py-2 text-right font-medium"><StatLabel statKey="standings.GB" label="GB" /></th>
                  </tr>
                </thead>
                <tbody>
                  {standings.map((s) => {
                    const mine = s.team === me
                    return (
                      <tr key={s.team} className={cn("border-b last:border-0", mine ? "bg-primary/[0.07] font-medium" : "hover:bg-muted/40")}>
                        <td className="tabular px-3 py-2 text-muted-foreground">{s.rank}</td>
                        <td className="px-2 py-2">
                          {s.team}
                          {mine && <span className="ml-2 rounded bg-primary px-1.5 py-0.5 text-[10px] text-primary-foreground">You</span>}
                        </td>
                        <td className="tabular px-2 py-2 text-right">{s.wins}</td>
                        <td className="tabular px-2 py-2 text-right">{s.losses}</td>
                        <td className="tabular px-2 py-2 text-right text-muted-foreground">{s.ties}</td>
                        <td className="tabular px-2 py-2 text-right">{fmtRate(s.pct)}</td>
                        <td className="hidden px-2 py-2 sm:table-cell">
                          <div className="h-1.5 rounded-full bg-muted">
                            <div
                              className={cn("h-full rounded-full", mine ? "bg-primary" : "bg-foreground/25")}
                              style={{ width: `${(s.pct / maxPct) * 100}%` }}
                            />
                          </div>
                        </td>
                        <td className="tabular px-3 py-2 text-right text-muted-foreground">{s.gb}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )
        }}
      </QueryView>
    </div>
  )
}
