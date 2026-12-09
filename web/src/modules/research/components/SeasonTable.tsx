import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table"
import { ArrowDown, ArrowUp } from "lucide-react"
import { useState } from "react"
import { formatValue } from "@/components/data/columns"
import { cn } from "@/lib/utils"
import type { StatRow } from "../api"
import { StatLabel } from "@/components/data/StatLabel"

/**
 * Compact year-by-year table with an optional pinned totals row (e.g. career). Sortable, no paging.
 * Pass columns from `columnsFromMeta`.
 */
export function SeasonTable({
  columns,
  rows,
  totals,
  className,
}: {
  columns: ColumnDef<StatRow, unknown>[]
  rows: StatRow[]
  totals?: StatRow | null
  className?: string
}) {
  const [sorting, setSorting] = useState<SortingState>([])
  // oxlint-disable-next-line react/incompatible-library -- TanStack Table is fine without React Compiler
  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  return (
    <div className={cn("overflow-x-auto rounded-lg border", className)}>
      <table className="w-full text-sm">
        <thead className="bg-muted">
          {table.getHeaderGroups().map((g) => (
            <tr key={g.id} className="border-b">
              {g.headers.map((h) => {
                const meta = h.column.columnDef.meta
                const sorted = h.column.getIsSorted()
                return (
                  <th
                    key={h.id}
                    className={cn(
                      "h-8 px-2.5 text-xs font-medium whitespace-nowrap text-muted-foreground",
                      meta?.numeric ? "text-right" : "text-left",
                      meta?.className,
                    )}
                  >
                    <button
                      type="button"
                      onClick={h.column.getToggleSortingHandler()}
                      className={cn(
                        "inline-flex items-center gap-1 select-none hover:text-foreground",
                        meta?.numeric && "flex-row-reverse",
                        sorted && "text-foreground",
                      )}
                    >
                      {typeof h.column.columnDef.header === "string" ? (
                        <StatLabel statKey={h.column.id} label={h.column.columnDef.header} />
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                      {sorted === "asc" ? (
                        <ArrowUp className="size-3" />
                      ) : sorted === "desc" ? (
                        <ArrowDown className="size-3" />
                      ) : (
                        <span className="size-3" />
                      )}
                    </button>
                  </th>
                )
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className="border-b transition-colors last:border-0 hover:bg-muted/50">
              {row.getVisibleCells().map((cell) => {
                const meta = cell.column.columnDef.meta
                return (
                  <td
                    key={cell.id}
                    style={meta?.cellStyle?.(cell.getValue())}
                    className={cn("px-2.5 py-1 whitespace-nowrap", meta?.numeric && "tabular text-right", meta?.className)}
                  >
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
        {totals && (
          <tfoot className="border-t font-semibold">
            <tr>
              {table.getVisibleLeafColumns().map((col) => {
                const meta = col.columnDef.meta
                const v = totals[col.id]
                return (
                  <td
                    key={col.id}
                    className={cn(
                      "px-2.5 py-1.5 whitespace-nowrap",
                      meta?.numeric && "tabular text-right",
                      meta?.className,
                    )}
                    style={{ background: "var(--muted)" }}
                  >
                    {v === undefined ? "" : typeof v === "string" ? v : formatValue(v, meta?.format)}
                  </td>
                )
              })}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}
