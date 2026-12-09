import { ArrowLeftRight, ArrowRightLeft, ChevronDown, ListChecks, X } from "lucide-react"
import { useState } from "react"
import { useParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { cn } from "@/lib/utils"
import { useLeagueAction, useRoster, type LeagueAction, type RosterPlayer } from "../../api"
import { CacheStatus, ConfirmDialog, QueryView } from "../../components/common"
import { RosterTable } from "../../components/RosterTable"
import { baseSlot, eligibleSlots, isActiveSlot, isBench, isILSlot, isInjured } from "../../lib"

function describe(a: LeagueAction): string {
  switch (a.kind) {
    case "start":
      return `Move ${a.player} into an active slot.`
    case "bench":
      return `Move ${a.player} to the bench.`
    case "il":
      return `Move ${a.player} to an IL slot.`
    case "move":
      return `Move ${a.player} to ${a.position}.`
    case "swap":
      return `Swap the roster slots of ${a.player1} and ${a.player2}.`
    default:
      return ""
  }
}

const TITLE: Partial<Record<LeagueAction["kind"], string>> = {
  start: "Start player",
  bench: "Bench player",
  il: "Move to IL",
  move: "Move player",
  swap: "Swap players",
}

function RowMenu({ p, onAction, onSwap, disabled }: {
  p: RosterPlayer
  onAction: (a: LeagueAction) => void
  onSwap: () => void
  disabled: boolean
}) {
  const slots = [...eligibleSlots(p.positions), "BN"].filter((s) => s !== baseSlot(p.slot))
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="xs" disabled={disabled}>
          Move <ChevronDown />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuLabel className="truncate">{p.name}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {(isBench(p.slot) || isILSlot(p.slot)) && (
          <DropdownMenuItem onSelect={() => onAction({ kind: "start", player: p.name })}>Start</DropdownMenuItem>
        )}
        {isActiveSlot(p.slot) && (
          <DropdownMenuItem onSelect={() => onAction({ kind: "bench", player: p.name })}>Bench</DropdownMenuItem>
        )}
        {!isILSlot(p.slot) && (
          <DropdownMenuItem
            onSelect={() => onAction({ kind: "il", player: p.name })}
            className={cn(isInjured(p.status) && "text-red-700 dark:text-red-400")}
          >
            Move to IL
          </DropdownMenuItem>
        )}
        <DropdownMenuSub>
          <DropdownMenuSubTrigger>Move to slot</DropdownMenuSubTrigger>
          <DropdownMenuSubContent>
            {slots.map((s) => (
              <DropdownMenuItem key={s} onSelect={() => onAction({ kind: "move", player: p.name, position: s })}>
                {s}
              </DropdownMenuItem>
            ))}
          </DropdownMenuSubContent>
        </DropdownMenuSub>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={onSwap}>
          <ArrowRightLeft />
          Swap with…
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export default function LeagueLineup() {
  const { leagueId = "" } = useParams()
  const q = useRoster(leagueId)
  const action = useLeagueAction(leagueId)
  const [pending, setPending] = useState<LeagueAction | null>(null)
  const [date, setDate] = useState("")
  const [swapFrom, setSwapFrom] = useState<RosterPlayer | null>(null)

  const confirm = () => {
    if (!pending) return
    action.mutate(pending.kind === "move" && date ? { ...pending, date } : pending)
    setPending(null)
    setDate("")
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-xs text-muted-foreground">
          Use <span className="font-medium text-foreground">Move</span> to start, bench, IL or re-slot a player, or swap two players.
        </p>
        <CacheStatus query={q} className="ml-auto" />
      </div>

      {swapFrom && (
        <div className="flex items-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 py-2 text-sm">
          <ArrowLeftRight className="size-4 text-primary" />
          <span>
            Swapping <strong>{swapFrom.name}</strong> ({baseSlot(swapFrom.slot)}) — pick the other player.
          </span>
          <Button variant="ghost" size="xs" className="ml-auto" onClick={() => setSwapFrom(null)}>
            <X />
            Cancel
          </Button>
        </div>
      )}

      <QueryView query={q} isEmpty={(d) => d.roster.length === 0} empty={<EmptyState icon={ListChecks} title="Empty roster" />}>
        {({ roster }) => (
          <RosterTable
            players={roster}
            rowClassName={(p) =>
              swapFrom ? (p.player_key === swapFrom.player_key ? "bg-primary/10" : "hover:bg-primary/5") : undefined
            }
            onRowClick={
              swapFrom
                ? (p) => {
                    if (p.player_key === swapFrom.player_key) return
                    setPending({ kind: "swap", player1: swapFrom.name, player2: p.name })
                    setSwapFrom(null)
                  }
                : undefined
            }
            actions={(p) =>
              swapFrom ? (
                p.player_key === swapFrom.player_key ? (
                  <span className="text-xs text-primary">Selected</span>
                ) : (
                  <Button variant="outline" size="xs">
                    Swap here
                  </Button>
                )
              ) : (
                <RowMenu p={p} disabled={action.isPending} onAction={setPending} onSwap={() => setSwapFrom(p)} />
              )
            }
          />
        )}
      </QueryView>

      <ConfirmDialog
        open={!!pending}
        onOpenChange={(o) => !o && setPending(null)}
        title={pending ? TITLE[pending.kind] : ""}
        description={pending ? describe(pending) : ""}
        confirmLabel="Confirm"
        onConfirm={confirm}
      >
        {pending?.kind === "move" && (
          <div className="grid gap-1.5">
            <Label htmlFor="move-date" className="text-xs">
              Date (optional — defaults to today)
            </Label>
            <Input id="move-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} className="h-8" />
          </div>
        )}
      </ConfirmDialog>
    </div>
  )
}
