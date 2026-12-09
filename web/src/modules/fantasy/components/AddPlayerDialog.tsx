import { Loader2, UserPlus } from "lucide-react"
import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useLeagueAction, useRoster, type PlayerRow } from "../api"
import { rosterSections } from "../lib"
import { SlotBadge, StatusBadge } from "./common"

const NO_DROP = "__none__"

/** Add a player, optionally dropping someone and bidding FAAB. */
export function AddPlayerDialog({ leagueId, player, onOpenChange, waiver }: {
  leagueId: string
  player: PlayerRow | null
  onOpenChange: (open: boolean) => void
  /** Show the FAAB field prominently (waiver claims). */
  waiver?: boolean
}) {
  const roster = useRoster(leagueId).data?.roster ?? []
  const action = useLeagueAction(leagueId)
  const [drop, setDrop] = useState(NO_DROP)
  const [faab, setFaab] = useState("")

  const close = () => {
    onOpenChange(false)
    setDrop(NO_DROP)
    setFaab("")
  }
  const submit = () => {
    if (!player) return
    action.mutate({
      kind: "add",
      player: player.name,
      drop: drop === NO_DROP ? undefined : drop,
      faab: faab === "" ? undefined : Math.max(0, Math.round(Number(faab))),
    })
    close()
  }

  return (
    <Dialog open={!!player} onOpenChange={(o) => !o && close()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            Add {player?.name} <StatusBadge status={player?.status} />
          </DialogTitle>
          <DialogDescription>
            {player?.team} · {player?.positions}
            {waiver ? " — on waivers, so this places a claim." : ""}
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <div className="grid gap-1.5">
            <Label className="text-xs">Drop</Label>
            <Select value={drop} onValueChange={setDrop}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" className="max-h-72">
                <SelectItem value={NO_DROP}>Nobody (open roster spot)</SelectItem>
                {rosterSections(roster).map((s) => (
                  <SelectGroup key={s.title}>
                    <SelectLabel>{s.title}</SelectLabel>
                    {s.rows.map((r) => (
                      <SelectItem key={r.player_key + r.slot} value={r.name}>
                        <SlotBadge slot={r.slot} />
                        {r.name}
                        <span className="text-xs text-muted-foreground">{r.positions}</span>
                      </SelectItem>
                    ))}
                  </SelectGroup>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="faab" className="text-xs">
              FAAB bid {waiver ? "" : "(FAAB leagues only)"}
            </Label>
            <div className="relative">
              <span className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-sm text-muted-foreground">$</span>
              <Input id="faab" type="number" min={0} inputMode="numeric" placeholder="0" value={faab} onChange={(e) => setFaab(e.target.value)} className="pl-6" />
            </div>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={close}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={action.isPending}>
            {action.isPending ? <Loader2 className="animate-spin" /> : <UserPlus />}
            {drop === NO_DROP ? "Add player" : "Add & drop"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
