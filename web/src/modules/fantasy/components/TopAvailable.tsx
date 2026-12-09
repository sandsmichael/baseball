import type { ColumnDef } from "@tanstack/react-table"
import { Sparkles } from "lucide-react"
import { useMemo, useState } from "react"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { LoadingState } from "@/components/data/LoadingState"
import { useTopAvailable, type TopAvailablePlayer } from "../api"
import { fmtStat, shortLeague } from "../lib"
import { CacheStatus, QueryView, SectionCard, Segmented, StatusBadge } from "./common"

const BAT = ["PA", "HR", "R", "RBI", "SB", "AVG"]
const PIT = ["IP", "W", "SV", "SO", "ERA", "WHIP"]

/** % owned as a soft green heat cell. */
export function OwnedCell({ pct }: { pct: number | null | undefined }) {
  if (pct === null || pct === undefined) return <span className="text-muted-foreground">—</span>
  const alpha = Math.min(1, Math.max(0, pct / 100))
  return (
    <span
      className="tabular inline-block min-w-11 rounded px-1.5 py-0.5 text-right font-medium"
      style={{ background: `color-mix(in oklch, var(--chart-2) ${Math.round(alpha * 55)}%, transparent)` }}
    >
      {pct.toFixed(0)}%
    </span>
  )
}

type TypeFilter = "all" | "batter" | "pitcher"

function columnsFor(players: TopAvailablePlayer[], withStats: boolean): ColumnDef<TopAvailablePlayer, unknown>[] {
  const cols: ColumnDef<TopAvailablePlayer, unknown>[] = [
    {
      id: "name",
      header: "Player",
      accessorKey: "name",
      cell: ({ row: { original: p } }) => (
        <div className="flex items-center gap-1.5">
          <span className="font-medium">{p.name}</span>
          <StatusBadge status={p.status} />
        </div>
      ),
    },
    {
      id: "pos",
      header: "Pos",
      accessorFn: (p) => `${p.team} · ${p.positions}`,
      cell: ({ getValue }) => <span className="text-muted-foreground">{getValue() as string}</span>,
    },
    {
      id: "team",
      header: "For team",
      accessorFn: (p) => p.my_team,
      cell: ({ row: { original: p } }) => (
        <div className="max-w-44 truncate text-xs">
          {p.my_team} <span className="text-muted-foreground">· {shortLeague(p.league)}</span>
        </div>
      ),
    },
    {
      id: "pct_owned",
      header: "% Own",
      accessorFn: (p) => p.pct_owned ?? undefined,
      sortDescFirst: true,
      meta: { numeric: true },
      cell: ({ row }) => <OwnedCell pct={row.original.pct_owned} />,
    },
  ]
  if (!withStats) return cols
  const stats = [
    ...(players.some((p) => p.type === "batter") ? BAT : []),
    ...(players.some((p) => p.type === "pitcher") ? PIT : []),
  ]
  for (const prefix of ["", "proj_"]) {
    for (const s of stats) {
      const key = `${prefix}${s}`
      if (!players.some((p) => p[key] != null)) continue
      cols.push({
        id: key,
        header: prefix ? `p${s}` : s,
        accessorFn: (p) => (p[key] as number | null) ?? undefined,
        sortDescFirst: true,
        sortUndefined: "last",
        meta: { numeric: true, label: prefix ? `Projected ${s}` : s, className: prefix ? "text-sky-700 dark:text-sky-300" : undefined },
        cell: ({ getValue }) => fmtStat(s, getValue()),
      })
    }
  }
  return cols
}

/** Best available player per league, optionally with current + projected (ATC) stats. */
export function TopAvailable() {
  const [withStats, setWithStats] = useState(false)
  const [type, setType] = useState<TypeFilter>("all")
  const q = useTopAvailable(withStats)

  const players = useMemo(
    () =>
      (q.data?.players ?? [])
        .filter((p) => type === "all" || p.type === type)
        .sort((a, b) => (b.pct_owned ?? 0) - (a.pct_owned ?? 0)),
    [q.data, type],
  )
  const columns = useMemo(() => columnsFor(players, withStats), [players, withStats])

  return (
    <SectionCard
      title="Top available"
      icon={Sparkles}
      actions={
        <>
          <Segmented
            aria-label="Player type"
            value={type}
            onChange={setType}
            options={[
              { value: "all", label: "All" },
              { value: "batter", label: "Bat" },
              { value: "pitcher", label: "Pit" },
            ]}
          />
          <Segmented
            aria-label="Detail"
            value={withStats ? "stats" : "basic"}
            onChange={(v) => setWithStats(v === "stats")}
            options={[
              { value: "basic", label: "Basic" },
              { value: "stats", label: "With stats" },
            ]}
          />
          <CacheStatus query={q} />
        </>
      }
    >
      <QueryView
        query={q}
        loading={<LoadingState label={withStats ? "Fetching stats and ATC projections…" : "Loading…"} />}
        isEmpty={() => players.length === 0}
        empty={<EmptyState title="Nobody available" description="No available players matched." />}
      >
        {() => (
          <DataTable
            columns={columns}
            data={players}
            pageSize={0}
            columnToggle={withStats}
            searchPlaceholder="Filter players…"
            maxHeight="420px"
            getRowId={(p) => `${p.league}-${p.player_key}`}
          />
        )}
      </QueryView>
    </SectionCard>
  )
}
