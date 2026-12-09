import { LayoutGrid, Rows3, Swords } from "lucide-react"
import { useSearchParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { PageHeader } from "@/components/layout/PageHeader"
import { cn } from "@/lib/utils"
import { useMatchupScores, type MatchupScore } from "../api"
import { CacheStatus, QueryView, Segmented } from "../components/common"
import { MatchupTable, MatchupTile } from "../components/MatchupViews"
import { YahooGate } from "../components/YahooGate"
import { outcome } from "../lib"

function Summary({ matchups }: { matchups: MatchupScore[] }) {
  const counts = { win: 0, loss: 0, tie: 0 }
  for (const m of matchups) {
    const o = outcome(m.my_points, m.opp_points)
    if (o) counts[o]++
  }
  const items = [
    { label: "Winning", n: counts.win, cls: "text-emerald-700 dark:text-emerald-400" },
    { label: "Losing", n: counts.loss, cls: "text-red-600 dark:text-red-400" },
    { label: "Tied", n: counts.tie, cls: "text-muted-foreground" },
  ]
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((i) => (
        <div key={i.label} className="flex items-baseline gap-1.5 rounded-lg border bg-card px-3 py-1.5">
          <span className={cn("tabular text-lg font-semibold", i.cls)}>{i.n}</span>
          <span className="text-xs text-muted-foreground">{i.label}</span>
        </div>
      ))}
    </div>
  )
}

function MatchupsBody() {
  const [params, setParams] = useSearchParams()
  const view = params.get("view") === "table" ? "table" : "tile"
  const q = useMatchupScores()
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {q.data && <Summary matchups={q.data.matchups} />}
        <div className="ml-auto flex items-center gap-2">
          <Segmented
            aria-label="View"
            value={view}
            onChange={(v) => setParams(v === "table" ? { view: "table" } : {}, { replace: true })}
            options={[
              { value: "tile", label: "Tiles", icon: LayoutGrid },
              { value: "table", label: "Table", icon: Rows3 },
            ]}
          />
          <CacheStatus query={q} />
        </div>
      </div>
      <QueryView
        query={q}
        loading={<LoadingState variant="cards" count={3} />}
        isEmpty={(d) => d.matchups.length === 0}
        empty={<EmptyState icon={Swords} title="No matchups this week" description="Head-to-head leagues show here once a week is underway." />}
      >
        {(d) =>
          view === "table" ? (
            <MatchupTable matchups={d.matchups} />
          ) : (
            <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
              {d.matchups.map((m) => (
                <MatchupTile key={m.league_id} m={m} />
              ))}
            </div>
          )
        }
      </QueryView>
    </div>
  )
}

export default function Matchups() {
  return (
    <>
      <PageHeader title="Matchups" description="This week’s head-to-head scores across every league." />
      <YahooGate>
        <MatchupsBody />
      </YahooGate>
    </>
  )
}
