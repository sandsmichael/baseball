import { useMemo, useState } from "react"
import type { ColumnDef } from "@tanstack/react-table"
import { DataTable } from "@/components/data/DataTable"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { DraftSaveControls } from "./DraftSaveControls"
import type { StatRow } from "../api"

const draftPlayerId = (row: StatRow) => String(row.IDfg ?? row.mlbam_id ?? `${row.Name}-${row.Team}`)

export function DraftOrderTable({ rows, columns, storageKey, score }: {
  rows: StatRow[]; columns: ColumnDef<StatRow>[]; storageKey: string; score: string
}) {
  const [order, setOrder] = useState<string[]>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]")
      return Array.isArray(saved) && saved.every((id) => typeof id === "string") ? [...new Set(saved)] : []
    } catch { return [] }
  })
  const [dirty, setDirty] = useState(order.length > 0)
  const [saving, setSaving] = useState(false)
  const [revision, setRevision] = useState(0)
  const ordered = useMemo(() => {
    const positions = new Map(order.map((id, i) => [id, i]))
    return [...rows].sort((a, b) => {
      const ap = positions.get(draftPlayerId(a)), bp = positions.get(draftPlayerId(b))
      if (ap !== undefined || bp !== undefined) return (ap ?? Infinity) - (bp ?? Infinity)
      const av = typeof a[score] === "number" ? a[score] as number : -Infinity
      const bv = typeof b[score] === "number" ? b[score] as number : -Infinity
      return bv - av || String(a.Name).localeCompare(String(b.Name))
    }).map((row, i) => ({ ...row, manual_rank: i + 1 }))
  }, [rows, order, score])
  const move = (id: string, position: number) => {
    if (!Number.isInteger(position) || position < 1 || position > ordered.length) return
    if (ordered[position - 1] && draftPlayerId(ordered[position - 1]) === id) return
    const next = ordered.map(draftPlayerId).filter((key) => key !== id)
    next.splice(position - 1, 0, id)
    setOrder(next)
    setDirty(true)
  }
  const rankColumn: ColumnDef<StatRow> = {
    id: "manual_rank", accessorKey: "manual_rank", header: "My rank", sortDescFirst: false,
    enableHiding: false,
    cell: ({ row }) => <Input key={`${draftPlayerId(row.original)}-${row.original.manual_rank}`}
      disabled={saving} type="number" min={1} max={ordered.length} defaultValue={Number(row.original.manual_rank)}
      className="h-7 w-20 tabular" aria-label={`Draft rank for ${row.original.Name}`}
      onBlur={(event) => {
        const value = Number(event.target.value)
        move(draftPlayerId(row.original), value)
        if (!Number.isInteger(value) || value < 1 || value > ordered.length) event.target.value = String(row.original.manual_rank)
      }} onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur() }} />,
  }
  return <div className="space-y-3">
    <DraftSaveControls context={storageKey}
      order={[...ordered.map(draftPlayerId), ...order.filter((id) => !ordered.some((row) => draftPlayerId(row) === id))]}
      dirty={dirty} onBusy={setSaving}
      onLoad={(next) => { setOrder(next); setDirty(false); setRevision((v) => v + 1) }}
      onSaved={(next) => {
        setOrder(next); setDirty(false)
        try { localStorage.removeItem(storageKey) } catch { /* Server save already succeeded. */ }
      }}
      onDelete={() => setDirty(true)} />
    <div className="flex flex-wrap items-center gap-2">
      <Button size="sm" variant="outline" onClick={() => setRevision((v) => v + 1)}>Show my order</Button>
      <Button size="sm" variant="ghost" disabled={saving} onClick={() => {
        setOrder([]); setRevision((v) => v + 1); setDirty(true)
      }}>Reset to calculated ranking</Button>
    </div>
    <p className="text-xs text-muted-foreground">Edit My rank to move a player to an exact position, then save. Save order updates the loaded version; Save as new creates a separate named version. Versions are stored on the server for each player type, provider and season. Sorting columns does not change your saved order.</p>
    <DataTable key={revision} columns={[rankColumn, ...columns]} data={ordered}
      initialSorting={[{ id: "manual_rank", desc: false }]} getRowId={draftPlayerId} pageSize={100}
      searchPlaceholder="Filter players or teams…" />
  </div>
}
