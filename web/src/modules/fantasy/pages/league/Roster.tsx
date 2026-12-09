import { ArrowLeftRight, Trash2, Users } from "lucide-react"
import { useState } from "react"
import { Link, useParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { Button } from "@/components/ui/button"
import { useLeagueAction, useRoster, useTransactions, type RosterPlayer } from "../../api"
import { CacheStatus, ConfirmDialog, QueryView } from "../../components/common"
import { RosterTable } from "../../components/RosterTable"
import { isActiveSlot, isBench, isILSlot, isInjured, statusTone } from "../../lib"

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-lg border bg-card px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={`tabular text-lg font-semibold ${tone ?? ""}`}>{value}</div>
    </div>
  )
}

export default function LeagueRoster() {
  const { leagueId = "" } = useParams()
  const q = useRoster(leagueId)
  const txns = useTransactions(leagueId)
  const action = useLeagueAction(leagueId)
  const [drop, setDrop] = useState<RosterPlayer | null>(null)
  const pending = txns.data?.transactions.length ?? 0

  return (
    <div className="space-y-4">
      <QueryView
        query={q}
        isEmpty={(d) => d.roster.length === 0}
        empty={<EmptyState icon={Users} title="Empty roster" />}
      >
        {({ roster }) => (
          <>
            <div className="flex flex-wrap items-end gap-2">
              <Stat label="Players" value={roster.length} />
              <Stat label="Active" value={roster.filter((p) => isActiveSlot(p.slot)).length} />
              <Stat label="Bench" value={roster.filter((p) => isBench(p.slot)).length} />
              <Stat label="IL / NA" value={roster.filter((p) => isILSlot(p.slot)).length} />
              <Stat
                label="Hurt / DTD"
                value={roster.filter((p) => isInjured(p.status) || statusTone(p.status) === "warn").length}
                tone="text-amber-700 dark:text-amber-400"
              />
              <div className="ml-auto flex items-center gap-2">
                {pending > 0 && (
                  <Button variant="outline" size="sm" asChild>
                    <Link to="../transactions">
                      <ArrowLeftRight />
                      {pending} pending
                    </Link>
                  </Button>
                )}
                <CacheStatus query={q} />
              </div>
            </div>
            <RosterTable
              players={roster}
              actions={(p) => (
                <Button
                  variant="ghost"
                  size="xs"
                  className="text-muted-foreground hover:text-destructive"
                  disabled={action.isPending}
                  onClick={() => setDrop(p)}
                >
                  <Trash2 />
                  Drop
                </Button>
              )}
            />
          </>
        )}
      </QueryView>
      <ConfirmDialog
        open={!!drop}
        onOpenChange={(o) => !o && setDrop(null)}
        title={`Drop ${drop?.name}?`}
        description="He goes to waivers and you can't undo this from here."
        confirmLabel="Drop player"
        destructive
        onConfirm={() => {
          if (drop) action.mutate({ kind: "drop", player: drop.name })
          setDrop(null)
        }}
      />
    </div>
  )
}
