import type { ColumnDef } from "@tanstack/react-table"
import { ArrowRight, TrendingUp } from "lucide-react"
import { useMemo, useState } from "react"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { cn, fmtNum, fmtSigned } from "@/lib/utils"
import { useUpgrades, type Upgrade } from "../api"
import { shortLeague, WIN_TEXT } from "../lib"
import { CacheStatus, QueryView, SectionCard, SlotBadge } from "./common"
import { SystemPicker } from "./Pickers"
import { OwnedCell } from "./TopAvailable"

const delta = (v: number | null) => (
  <span className={cn("tabular font-medium", v !== null && v > 0 ? WIN_TEXT : "text-muted-foreground")}>
    {fmtSigned(v, 2)}
  </span>
)

const COLUMNS: ColumnDef<Upgrade, unknown>[] = [
  {
    id: "swap",
    header: "Add → drop",
    accessorFn: (u) => u.available,
    cell: ({ row: { original: u } }) => (
      <div className="flex items-center gap-1.5">
        <span className="font-medium text-emerald-700 dark:text-emerald-400">{u.available}</span>
        <ArrowRight className="size-3 text-muted-foreground" />
        <span className="text-muted-foreground">{u.rostered}</span>
        <SlotBadge slot={u.rostered_slot} />
      </div>
    ),
  },
  {
    id: "avail_pct_owned",
    header: "% Own",
    accessorFn: (u) => u.avail_pct_owned ?? undefined,
    sortDescFirst: true,
    meta: { numeric: true },
    cell: ({ row }) => <OwnedCell pct={row.original.avail_pct_owned} />,
  },
  {
    id: "scores",
    header: "Now",
    accessorFn: (u) => u.avail_curr_score ?? undefined,
    sortDescFirst: true,
    meta: { numeric: true, label: "Current score (add vs drop)" },
    cell: ({ row: { original: u } }) => (
      <span className="tabular text-muted-foreground">
        <span className="text-foreground">{fmtNum(u.avail_curr_score, 2)}</span> / {fmtNum(u.rostered_curr_score, 2)}
      </span>
    ),
  },
  {
    id: "proj",
    header: "Proj",
    accessorFn: (u) => u.avail_proj_score ?? undefined,
    sortDescFirst: true,
    meta: { numeric: true, label: "Projected score (add vs drop)" },
    cell: ({ row: { original: u } }) => (
      <span className="tabular text-muted-foreground">
        <span className="text-foreground">{fmtNum(u.avail_proj_score, 2)}</span> / {fmtNum(u.rostered_proj_score, 2)}
      </span>
    ),
  },
  {
    id: "curr_improvement",
    header: "Δ now",
    accessorFn: (u) => u.curr_improvement ?? undefined,
    sortDescFirst: true,
    sortUndefined: "last",
    meta: { numeric: true },
    cell: ({ row }) => delta(row.original.curr_improvement),
  },
  {
    id: "proj_improvement",
    header: "Δ proj",
    accessorFn: (u) => u.proj_improvement ?? undefined,
    sortDescFirst: true,
    sortUndefined: "last",
    meta: { numeric: true },
    cell: ({ row }) => delta(row.original.proj_improvement),
  },
  {
    id: "league",
    header: "Team",
    accessorFn: (u) => u.my_team,
    cell: ({ row: { original: u } }) => (
      <div className="max-w-44 truncate text-xs">
        {u.my_team} <span className="text-muted-foreground">· {shortLeague(u.league)}</span>
      </div>
    ),
  },
]

/** Available players who beat someone on your roster at the same slot (current + projected z-scores). */
export function Upgrades() {
  const [system, setSystem] = useState("steamerr")
  const q = useUpgrades(system)
  const rows = useMemo(() => q.data?.upgrades ?? [], [q.data])
  return (
    <SectionCard
      title="Upgrade candidates"
      icon={TrendingUp}
      count={q.data ? rows.length : undefined}
      actions={
        <>
          <SystemPicker value={system} onChange={setSystem} />
          <CacheStatus query={q} />
        </>
      }
    >
      <QueryView
        query={q}
        loading={<LoadingState label="Analysing every league — this can take up to 90 seconds…" />}
        isEmpty={() => rows.length === 0}
        empty={<EmptyState icon={TrendingUp} title="No upgrades found" description="Every roster spot beats the best available player." />}
      >
        {() => (
          <DataTable
            columns={COLUMNS}
            data={rows}
            pageSize={15}
            columnToggle={false}
            searchPlaceholder="Filter upgrades…"
            maxHeight="420px"
            initialSorting={[{ id: "proj_improvement", desc: true }]}
          />
        )}
      </QueryView>
    </SectionCard>
  )
}
