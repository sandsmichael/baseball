import type { ColumnDef } from "@tanstack/react-table"
import { Search, UserPlus } from "lucide-react"
import { useEffect, useMemo, useState } from "react"
import { useParams, useSearchParams } from "react-router"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useAvailable, useLeagueSearch, type AvailablePlayer, type PlayerRow } from "../../api"
import { AddPlayerDialog } from "../../components/AddPlayerDialog"
import { CacheStatus, QueryView, Segmented, StatusBadge } from "../../components/common"
import { Picker, SystemPicker } from "../../components/Pickers"
import { OwnedCell } from "../../components/TopAvailable"
import { useParamState } from "../../hooks"
import { fmtStat } from "../../lib"

const POSITIONS = ["All", "C", "1B", "2B", "3B", "SS", "OF", "Util", "SP", "RP", "P"]
const BAT = ["PA", "HR", "R", "RBI", "SB", "AVG", "OBP", "SLG", "OPS", "wRC+"]
const PIT = ["IP", "W", "SV", "HLD", "SO", "ERA", "WHIP", "K/9"]
type Mode = "waivers" | "fa" | "search"

function playerCell(p: PlayerRow) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="font-medium">{p.name}</span>
      <StatusBadge status={p.status} />
    </div>
  )
}

function columnsFor(rows: AvailablePlayer[], onAdd: (p: AvailablePlayer) => void): ColumnDef<AvailablePlayer, unknown>[] {
  const stats = [...(rows.some((r) => !r.is_pitcher) ? BAT : []), ...(rows.some((r) => r.is_pitcher) ? PIT : [])].filter((s) =>
    rows.some((r) => r.projections[s] != null),
  )
  return [
    {
      id: "add",
      header: "",
      enableSorting: false,
      enableHiding: false,
      meta: { className: "w-0" },
      cell: ({ row }) => (
        <Button size="xs" onClick={() => onAdd(row.original)}>
          <UserPlus />
          Add
        </Button>
      ),
    },
    { id: "name", header: "Player", accessorKey: "name", cell: ({ row }) => playerCell(row.original) },
    {
      id: "pos",
      header: "Team · Pos",
      accessorFn: (p) => `${p.team} · ${p.positions}`,
      cell: ({ getValue }) => <span className="text-muted-foreground">{getValue() as string}</span>,
    },
    {
      id: "pct_owned",
      header: "% Own",
      accessorFn: (p) => p.pct_owned ?? undefined,
      sortDescFirst: true,
      sortUndefined: "last",
      meta: { numeric: true },
      cell: ({ row }) => <OwnedCell pct={row.original.pct_owned} />,
    },
    ...stats.map(
      (s): ColumnDef<AvailablePlayer, unknown> => ({
        id: s,
        header: s,
        accessorFn: (p) => p.projections[s] ?? undefined,
        sortDescFirst: !["ERA", "WHIP"].includes(s),
        sortUndefined: "last",
        meta: { numeric: true, label: `Proj ${s}` },
        cell: ({ getValue }) => fmtStat(s, getValue()),
      }),
    ),
  ]
}

function SearchResults({ leagueId, onAdd }: { leagueId: string; onAdd: (p: PlayerRow) => void }) {
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get("q") ?? "")
  const q = params.get("q") ?? ""
  useEffect(() => {
    const t = setTimeout(() => {
      if (text.trim() !== q)
        setParams(
          (p) => {
            if (text.trim()) p.set("q", text.trim())
            else p.delete("q")
            return p
          },
          { replace: true },
        )
    }, 350)
    return () => clearTimeout(t)
  }, [text, q, setParams])
  const res = useLeagueSearch(leagueId, q)
  const players = res.data?.players ?? []
  return (
    <div className="space-y-3">
      <div className="relative max-w-sm">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Search any player by name…" className="pl-8" />
      </div>
      {q.length < 2 ? (
        <EmptyState icon={Search} title="Search this league" description="Find any player and add him if he's available." />
      ) : res.isError ? (
        <ErrorState error={res.error} onRetry={() => void res.refetch()} />
      ) : res.isPending ? (
        <LoadingState variant="table" count={4} />
      ) : players.length === 0 ? (
        <EmptyState title={`No players match “${q}”`} />
      ) : (
        <ul className="divide-y rounded-lg border">
          {players.map((p) => (
            <li key={p.player_key} className="flex items-center gap-3 px-3 py-2">
              {p.headshot_url ? (
                <img src={p.headshot_url} alt="" className="size-8 rounded-full bg-muted object-cover" />
              ) : (
                <div className="size-8 rounded-full bg-muted" />
              )}
              <div className="min-w-0 flex-1">
                {playerCell(p)}
                <div className="text-xs text-muted-foreground">
                  {p.team} · {p.positions}
                </div>
              </div>
              <Button size="xs" variant="outline" onClick={() => onAdd(p)}>
                <UserPlus />
                Add
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function LeagueWaivers() {
  const { leagueId = "" } = useParams()
  const [params, setParams] = useSearchParams()
  const mode = (["waivers", "fa", "search"].includes(params.get("mode") ?? "") ? params.get("mode") : "waivers") as Mode
  const position = params.get("position") ?? "All"
  const system = params.get("system") ?? "steamer"
  const [adding, setAdding] = useState<PlayerRow | null>(null)

  const set = (key: string, value: string, fallback: string) =>
    setParams(
      (p) => {
        if (value === fallback) p.delete(key)
        else p.set(key, value)
        return p
      },
      { replace: true },
    )

  const q = useAvailable(
    leagueId,
    { mode: mode === "fa" ? "fa" : "waivers", position: position === "All" ? undefined : position, proj_system: system, count: 50 },
    mode !== "search",
  )
  const pitcherPos = ["SP", "RP", "P"].includes(position)
  const [kindParam, setKind] = useParamState("kind", "")
  const kind = pitcherPos ? "pit" : kindParam || "bat"
  const rows = useMemo(() => (q.data?.players ?? []).filter((p) => p.is_pitcher === (kind === "pit")), [q.data, kind])
  const columns = useMemo(() => columnsFor(rows, setAdding), [rows])

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Segmented
          aria-label="Source"
          value={mode}
          onChange={(v) => set("mode", v, "waivers")}
          options={[
            { value: "waivers", label: "Waivers" },
            { value: "fa", label: "Free agents" },
            { value: "search", label: "Search", icon: Search },
          ]}
        />
        {mode !== "search" && (
          <>
            <Picker label="Pos" value={position} onChange={(v) => set("position", v, "All")} options={POSITIONS.map((p) => ({ value: p, label: p }))} className="min-w-24" />
            {position === "All" && (
              <Segmented
                aria-label="Player type"
                value={kind}
                onChange={(v) => setKind(v === "bat" ? "" : v)}
                options={[
                  { value: "bat", label: "Batters" },
                  { value: "pit", label: "Pitchers" },
                ]}
              />
            )}
            <SystemPicker value={system} onChange={(v) => set("system", v, "steamer")} />
            <CacheStatus query={q} className="ml-auto" />
          </>
        )}
      </div>

      {mode === "search" ? (
        <SearchResults leagueId={leagueId} onAdd={setAdding} />
      ) : (
        <QueryView
          query={q}
          isEmpty={() => rows.length === 0}
          empty={<EmptyState icon={UserPlus} title="No players" description="Nobody available at this position." />}
        >
          {() => (
            <DataTable
              columns={columns}
              data={rows}
              pageSize={25}
              searchPlaceholder="Filter by name…"
              getRowId={(p) => p.player_key}
              initialSorting={[{ id: "pct_owned", desc: true }]}
            />
          )}
        </QueryView>
      )}

      <AddPlayerDialog leagueId={leagueId} player={adding} onOpenChange={(o) => !o && setAdding(null)} waiver={mode === "waivers"} />
    </div>
  )
}
