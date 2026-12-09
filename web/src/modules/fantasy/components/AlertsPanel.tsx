import {
  Ambulance,
  BellRing,
  CalendarCheck,
  CheckCircle2,
  CircleDashed,
  HeartPulse,
  ThermometerSun,
  UserX,
  type LucideIcon,
} from "lucide-react"
import { useState, type ReactNode } from "react"
import { Link } from "react-router"
import { Skeleton } from "@/components/ui/skeleton"
import { Button } from "@/components/ui/button"
import { errorText } from "@/lib/api"
import { cn } from "@/lib/utils"
import {
  useAlerts,
  useEmptySlots,
  useLeagueAction,
  useLeagueLookup,
  type AlertKind,
  type AlertRow,
  type EmptySlot,
  type LeagueAction,
} from "../api"
import { shortLeague, type Tone } from "../lib"
import { CacheStatus, ConfirmDialog, InlineNote, SectionCard, SlotBadge, StatusBadge } from "./common"

type ActionKind = Extract<LeagueAction["kind"], "start" | "bench" | "il">

interface GroupDef {
  kind: AlertKind
  title: string
  hint: string
  icon: LucideIcon
  tone: Tone
  empty: string
  action?: { kind: ActionKind; label: string; confirm: (name: string) => string }
}

const GROUPS: GroupDef[] = [
  {
    kind: "lineup-scratches",
    title: "Not in today's lineup",
    hint: "Active batters confirmed not starting",
    icon: UserX,
    tone: "bad",
    empty: "All active batters are in today's lineup.",
    action: { kind: "bench", label: "Bench", confirm: (n) => `Move ${n} to the bench?` },
  },
  {
    kind: "benched-starters",
    title: "Probable SPs on bench",
    hint: "Today's probable starters sitting on your bench",
    icon: CalendarCheck,
    tone: "good",
    empty: "No probable starters on the bench.",
    action: { kind: "start", label: "Start", confirm: (n) => `Start ${n} today?` },
  },
  {
    kind: "il-candidates",
    title: "IL-eligible, not on IL",
    hint: "Injured players taking up an active or bench slot",
    icon: Ambulance,
    tone: "bad",
    empty: "All injured players are on the IL.",
    action: { kind: "il", label: "Move to IL", confirm: (n) => `Move ${n} to an IL slot?` },
  },
  {
    kind: "dtd-candidates",
    title: "Day-to-day in active slot",
    hint: "DTD players who may not play",
    icon: ThermometerSun,
    tone: "warn",
    empty: "No DTD players in active slots.",
    action: { kind: "bench", label: "Bench", confirm: (n) => `Move ${n} to the bench?` },
  },
  {
    kind: "il-overflow",
    title: "Healthy in IL slot",
    hint: "Activated players still stashed in IL / NA",
    icon: HeartPulse,
    tone: "accent",
    empty: "No healthy players in IL slots.",
    action: {
      kind: "start",
      label: "Activate",
      confirm: (n) => `Activate ${n}? There must be an open roster spot, or the move will fail.`,
    },
  },
]

const ICON_TONE: Record<Tone, string> = {
  good: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10",
  bad: "text-red-600 dark:text-red-400 bg-red-500/10",
  warn: "text-amber-600 dark:text-amber-400 bg-amber-500/10",
  info: "text-sky-600 dark:text-sky-400 bg-sky-500/10",
  accent: "text-violet-600 dark:text-violet-400 bg-violet-500/10",
  muted: "text-muted-foreground bg-muted",
  neutral: "text-muted-foreground bg-muted",
}

function GroupShell({ title, hint, icon: Icon, tone, count, loading, children }: {
  title: string
  hint: string
  icon: LucideIcon
  tone: Tone
  count: number
  loading: boolean
  children: ReactNode
}) {
  const active = count > 0
  return (
    <div className={cn("flex min-w-0 flex-col rounded-lg border", active ? "bg-background" : "bg-muted/30")}>
      <div className="flex items-center gap-2.5 px-3 py-2.5">
        <div className={cn("flex size-7 shrink-0 items-center justify-center rounded-md", active ? ICON_TONE[tone] : ICON_TONE.muted)}>
          <Icon className="size-4" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{title}</div>
          <div className="truncate text-xs text-muted-foreground">{hint}</div>
        </div>
        {loading ? (
          <Skeleton className="h-5 w-6" />
        ) : (
          <span
            className={cn(
              "tabular rounded-full px-2 text-xs font-semibold",
              active ? ICON_TONE[tone] : "text-muted-foreground",
            )}
          >
            {count}
          </span>
        )}
      </div>
      <div className="border-t px-3 py-1.5">{children}</div>
    </div>
  )
}

function AlertActionButton({ row, leagueId, def }: { row: AlertRow; leagueId: string; def: NonNullable<GroupDef["action"]> }) {
  const [open, setOpen] = useState(false)
  const action = useLeagueAction(leagueId)
  return (
    <>
      <Button variant="outline" size="xs" disabled={action.isPending} onClick={() => setOpen(true)}>
        {def.label}
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title={`${def.label}: ${row.name}`}
        description={`${def.confirm(row.name)} (${row.my_team} · ${shortLeague(row.league)})`}
        confirmLabel={def.label}
        onConfirm={() => {
          setOpen(false)
          action.mutate({ kind: def.kind, player: row.name })
        }}
      />
    </>
  )
}

function AlertGroup({ def }: { def: GroupDef }) {
  const q = useAlerts(def.kind)
  const { byName } = useLeagueLookup()
  const rows = q.data?.candidates ?? []
  return (
    <GroupShell {...def} count={rows.length} loading={q.isPending}>
      {q.isError ? (
        <InlineNote className="text-destructive">{errorText(q.error)}</InlineNote>
      ) : q.isPending ? (
        <Skeleton className="my-1 h-4 w-3/4" />
      ) : rows.length === 0 ? (
        <InlineNote icon={CheckCircle2}>{def.empty}</InlineNote>
      ) : (
        <ul className="divide-y">
          {rows.map((r) => {
            const league = byName(r.league)
            return (
              <li key={`${r.league}-${r.player_key}`} className="flex items-center gap-2 py-1.5">
                <SlotBadge slot={r.slot} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-sm font-medium">{r.name}</span>
                    <StatusBadge status={r.status} />
                  </div>
                  <div className="truncate text-xs text-muted-foreground">
                    {r.mlb_team} · {r.positions} ·{" "}
                    {league ? (
                      <Link to={`/fantasy/leagues/${league.league_id}/lineup`} className="hover:text-foreground hover:underline">
                        {r.my_team}
                      </Link>
                    ) : (
                      r.my_team
                    )}
                  </div>
                </div>
                {def.action && league && <AlertActionButton row={r} leagueId={league.league_id} def={def.action} />}
              </li>
            )
          })}
        </ul>
      )}
    </GroupShell>
  )
}

function EmptySlotsGroup() {
  const q = useEmptySlots()
  const rows: EmptySlot[] = q.data?.empty_slots ?? []
  return (
    <GroupShell
      title="Empty roster slots"
      hint="Open slots you could fill from waivers"
      icon={CircleDashed}
      tone="warn"
      count={rows.length}
      loading={q.isPending}
    >
      {q.isError ? (
        <InlineNote className="text-destructive">{errorText(q.error)}</InlineNote>
      ) : q.isPending ? (
        <Skeleton className="my-1 h-4 w-3/4" />
      ) : rows.length === 0 ? (
        <InlineNote icon={CheckCircle2}>Every roster spot is filled.</InlineNote>
      ) : (
        <ul className="divide-y">
          {rows.map((s) => (
            <li key={`${s.league_id}-${s.slot}`} className="flex items-center gap-2 py-1.5">
              <SlotBadge slot={s.slot} />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">
                  <span className="tabular text-amber-700 dark:text-amber-400">{s.empty_count}</span> of {s.expected} open
                </div>
                <div className="truncate text-xs text-muted-foreground">
                  {s.my_team} · {shortLeague(s.league)}
                </div>
              </div>
              <Button variant="outline" size="xs" asChild>
                <Link to={`/fantasy/leagues/${s.league_id}/waivers${s.slot === "BN" ? "" : `?position=${encodeURIComponent(s.slot)}`}`}>Fill</Link>
              </Button>
            </li>
          ))}
        </ul>
      )}
    </GroupShell>
  )
}

/** Combined refresh state for all six alert queries. */
function useAlertsRefreshable() {
  const empty = useEmptySlots()
  const alerts = [
    useAlerts("lineup-scratches"),
    useAlerts("benched-starters"),
    useAlerts("il-candidates"),
    useAlerts("dtd-candidates"),
    useAlerts("il-overflow"),
  ]
  const qs = [empty, ...alerts]
  const ages = qs.map((q) => q.data?.cached_age ?? 0)
  const total = (empty.data?.empty_slots.length ?? 0) + alerts.reduce((n, q) => n + (q.data?.candidates.length ?? 0), 0)
  return {
    total,
    loaded: qs.every((q) => !q.isPending),
    refreshable: {
      data: { cached_age: Math.max(...ages) },
      dataUpdatedAt: Math.min(...qs.map((q) => q.dataUpdatedAt).filter(Boolean)) || 0,
      isFetching: qs.some((q) => q.isFetching),
      refresh: () => Promise.all(qs.map((q) => q.refresh())),
    },
  }
}

export function AlertsPanel() {
  const { total, loaded, refreshable } = useAlertsRefreshable()
  return (
    <SectionCard
      title="Alerts"
      icon={BellRing}
      count={loaded ? total : undefined}
      description="Lineup and roster issues across every league"
      actions={<CacheStatus query={refreshable} />}
    >
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        <EmptySlotsGroup />
        {GROUPS.map((g) => (
          <AlertGroup key={g.kind} def={g} />
        ))}
      </div>
    </SectionCard>
  )
}
