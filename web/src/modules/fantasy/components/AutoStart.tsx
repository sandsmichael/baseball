import { AlertTriangle, ArrowRight, CheckCircle2, Loader2, Zap } from "lucide-react"
import { useState } from "react"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { ScrollArea } from "@/components/ui/scroll-area"
import { actionErrorText, useAutoStartPitchers, useYahooConfigured, type AutoStartResult } from "../api"
import { shortLeague } from "../lib"
import { SlotBadge } from "./common"
import { Picker } from "./Pickers"

const fmtDate = (d: string) => {
  const date = new Date(`${d}T12:00:00`)
  return Number.isNaN(date.getTime())
    ? d
    : date.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })
}

function Results({ results }: { results: AutoStartResult[] }) {
  const moves = results.filter((r) => r.status === "ok" && r.started)
  const errors = results.filter((r) => r.status === "error")
  const byDate = new Map<string, AutoStartResult[]>()
  for (const r of moves) byDate.set(r.date, [...(byDate.get(r.date) ?? []), r])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-xs">
        <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/10 px-2 py-1 font-medium text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 className="size-3.5" />
          {moves.length} {moves.length === 1 ? "swap" : "swaps"} made
        </span>
        {errors.length > 0 && (
          <span className="inline-flex items-center gap-1 rounded-md bg-red-500/10 px-2 py-1 font-medium text-red-700 dark:text-red-300">
            <AlertTriangle className="size-3.5" />
            {errors.length} {errors.length === 1 ? "error" : "errors"}
          </span>
        )}
      </div>

      {moves.length === 0 && errors.length === 0 && (
        <p className="rounded-lg border border-dashed py-8 text-center text-sm text-muted-foreground">
          No swaps needed — every lineup already starts its probable SPs.
        </p>
      )}

      {[...byDate.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([date, rows]) => (
          <section key={date} className="space-y-1.5">
            <h3 className="text-xs font-semibold text-muted-foreground">{fmtDate(date)}</h3>
            <ul className="divide-y rounded-lg border">
              {rows.map((r, i) => (
                <li key={i} className="grid gap-1.5 px-3 py-2 sm:grid-cols-[minmax(0,10rem)_1fr_1fr] sm:items-center sm:gap-3">
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium">{r.my_team}</div>
                    <div className="truncate text-xs text-muted-foreground">{shortLeague(r.league)}</div>
                  </div>
                  <div className="flex min-w-0 items-center gap-1.5 text-sm">
                    <span className="truncate font-medium text-emerald-700 dark:text-emerald-400">{r.started}</span>
                    <SlotBadge slot={r.started_from ?? "BN"} />
                    <ArrowRight className="size-3 shrink-0 text-muted-foreground" />
                    <SlotBadge slot="SP" />
                  </div>
                  <div className="flex min-w-0 items-center gap-1.5 text-sm">
                    <span className="truncate text-muted-foreground">{r.benched ?? "—"}</span>
                    {r.benched && (
                      <>
                        <SlotBadge slot={r.benched_from ?? "SP"} />
                        <ArrowRight className="size-3 shrink-0 text-muted-foreground" />
                        <SlotBadge slot="BN" />
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}

      {errors.length > 0 && (
        <section className="space-y-1.5">
          <h3 className="text-xs font-semibold text-destructive">Errors</h3>
          <ul className="space-y-1 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-xs">
            {errors.map((r, i) => (
              <li key={i}>
                <span className="font-medium">
                  {shortLeague(r.league)} · {fmtDate(r.date)}
                </span>
                {r.started && (
                  <span className="text-muted-foreground">
                    {" "}
                    — {r.started} ↔ {r.benched ?? "?"}
                  </span>
                )}
                : {r.error ?? "Unknown error"}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

const DAY_OPTIONS = Array.from({ length: 14 }, (_, i) => ({ value: String(i + 1), label: `${i + 1} ${i ? "days" : "day"}` }))

/** "Auto-start SPs": confirm → run (can take minutes; Playwright) → results grouped by date. */
export function AutoStartButton() {
  const configured = useYahooConfigured()
  const [open, setOpen] = useState(false)
  const [days, setDays] = useState("6")
  const run = useAutoStartPitchers()

  const close = (o: boolean) => {
    if (run.isPending) return
    setOpen(o)
    if (!o) run.reset()
  }

  return (
    <>
      <Button size="sm" disabled={!configured} onClick={() => setOpen(true)}>
        {run.isPending ? <Loader2 className="animate-spin" /> : <Zap />}
        Auto-start SPs
      </Button>
      <Dialog open={open} onOpenChange={close}>
        <DialogContent className="sm:max-w-2xl" showCloseButton={!run.isPending}>
          <DialogHeader>
            <DialogTitle>{run.isSuccess ? "Auto-start results" : "Auto-start pitchers"}</DialogTitle>
            <DialogDescription>
              {run.isSuccess
                ? `${run.data.total} lineup checks over the next ${days} days.`
                : "For each day, start every probable SP sitting on your bench, swapping out an active pitcher who isn't pitching. Runs across all of your leagues."}
            </DialogDescription>
          </DialogHeader>

          {run.isSuccess ? (
            <ScrollArea className="max-h-[60vh] pr-3">
              <Results results={run.data.results} />
            </ScrollArea>
          ) : run.isError ? (
            <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
              {actionErrorText(run.error)}
            </div>
          ) : run.isPending ? (
            <div className="flex items-center gap-3 rounded-lg border bg-muted/40 p-4 text-sm">
              <Loader2 className="size-4 animate-spin text-primary" />
              <div>
                <div className="font-medium">Optimising lineups…</div>
                <div className="text-xs text-muted-foreground">This drives Yahoo in a browser and can take a few minutes.</div>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-3 text-sm">
              <span className="text-muted-foreground">Look ahead</span>
              <Picker value={days} onChange={setDays} options={DAY_OPTIONS} className="min-w-24" />
            </div>
          )}

          <DialogFooter>
            {run.isSuccess || run.isError ? (
              <Button variant="outline" onClick={() => close(false)}>
                Close
              </Button>
            ) : (
              <>
                <Button variant="outline" disabled={run.isPending} onClick={() => close(false)}>
                  Cancel
                </Button>
                <Button disabled={run.isPending} onClick={() => run.mutate(Number(days))}>
                  {run.isPending ? <Loader2 className="animate-spin" /> : <Zap />}
                  Run auto-start
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
