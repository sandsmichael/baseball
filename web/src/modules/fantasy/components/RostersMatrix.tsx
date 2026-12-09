import { Grid3x3 } from "lucide-react"
import { useMemo, useState } from "react"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { cn } from "@/lib/utils"
import { useAllRosters, type AllRosters } from "../api"
import { baseSlot, slotRank, slotTone } from "../lib"
import { CacheStatus, QueryView, SectionCard, SlotBadge } from "./common"

const ROW_TINT: Partial<Record<ReturnType<typeof slotTone>, string>> = {
  bad: "bg-red-500/[0.04]",
  warn: "bg-amber-500/[0.05]",
  muted: "bg-muted/40",
}

function Matrix({ rosters }: { rosters: AllRosters }) {
  const [hover, setHover] = useState<string | null>(null)
  const teams = Object.keys(rosters.teams)
  const slots = useMemo(() => [...rosters.slots].sort((a, b) => slotRank(a) - slotRank(b)), [rosters.slots])

  const exposure = useMemo(() => {
    const counts = new Map<string, number>()
    for (const t of teams) for (const p of Object.values(rosters.teams[t])) if (p) counts.set(p, (counts.get(p) ?? 0) + 1)
    return counts
  }, [rosters, teams])
  const multi = [...exposure.entries()].filter(([, n]) => n > 1).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))

  return (
    <div className="space-y-3">
      {multi.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="mr-1 text-muted-foreground">On multiple teams:</span>
          {multi.slice(0, 16).map(([name, n]) => (
            <button
              key={name}
              type="button"
              onMouseEnter={() => setHover(name)}
              onMouseLeave={() => setHover(null)}
              onClick={() => setHover((h) => (h === name ? null : name))}
              className={cn(
                "rounded-md border px-1.5 py-0.5 transition-colors hover:border-primary/50",
                hover === name && "border-primary/60 bg-primary/10",
              )}
            >
              {name} <span className="tabular text-muted-foreground">×{n}</span>
            </button>
          ))}
        </div>
      )}
      <div className="max-h-[70vh] overflow-auto rounded-lg border">
        <table className="w-full border-separate border-spacing-0 text-xs">
          <thead className="sticky top-0 z-20">
            <tr>
              <th className="sticky left-0 z-30 border-b bg-muted px-2 py-2 text-left font-medium text-muted-foreground">Slot</th>
              {teams.map((t) => (
                <th key={t} className="max-w-36 truncate border-b border-l bg-muted px-2 py-2 text-left font-medium whitespace-nowrap">
                  {t}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {slots.map((slot) => {
              const tint = ROW_TINT[slotTone(baseSlot(slot))]
              return (
                <tr key={slot} className={tint}>
                  <td className={cn("sticky left-0 z-10 border-b bg-background px-2 py-1")}>
                    <SlotBadge slot={slot} />
                  </td>
                  {teams.map((t) => {
                    const p = rosters.teams[t]?.[slot]
                    const n = p ? (exposure.get(p) ?? 0) : 0
                    return (
                      <td
                        key={t}
                        onMouseEnter={() => p && setHover(p)}
                        onMouseLeave={() => setHover(null)}
                        className={cn(
                          "border-b border-l px-2 py-1 whitespace-nowrap transition-colors",
                          p && hover === p && "bg-primary/12 font-medium text-foreground",
                        )}
                      >
                        {p ? (
                          <span className="inline-flex items-center gap-1">
                            {p}
                            {n > 1 && <sup className="tabular text-[10px] text-muted-foreground">{n}</sup>}
                          </span>
                        ) : (
                          <span className="text-muted-foreground/40">—</span>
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
    </div>
  )
}

/** Every one of your teams side by side, slot by slot; hover a player to see his exposure across leagues. */
export function RostersMatrix() {
  const q = useAllRosters()
  return (
    <SectionCard
      title="All rosters"
      icon={Grid3x3}
      description="Your teams side by side — hover a player to trace exposure"
      actions={<CacheStatus query={q} />}
    >
      <QueryView
        query={q}
        loading={<LoadingState label="Loading rosters across all leagues…" />}
        isEmpty={(d) => Object.keys(d.rosters.teams).length === 0}
        empty={<EmptyState title="No rosters" description="No teams found for this season." />}
      >
        {(d) => <Matrix rosters={d.rosters} />}
      </QueryView>
    </SectionCard>
  )
}
