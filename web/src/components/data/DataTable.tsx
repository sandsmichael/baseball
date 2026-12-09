import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type Column,
  type ColumnDef,
  type Header,
  type RowData,
  type SortingState,
  type VisibilityState,
} from "@tanstack/react-table"
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Columns3, Search } from "lucide-react"
import { useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { cn, fmtInt } from "@/lib/utils"
import { StatLabel } from "./StatLabel"

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** Right-align + tabular numerals. Auto-detected from the data when omitted. */
    numeric?: boolean
    /** Label for the column-visibility menu when the header isn't a string. */
    label?: string
    /** Extra classes for header and cells of this column. */
    className?: string
  }
}

export interface DataTableProps<T> {
  columns: ColumnDef<T, any>[] // eslint-disable-line @typescript-eslint/no-explicit-any
  data: T[]
  /** Global text filter input. Default true. */
  searchable?: boolean
  searchPlaceholder?: string
  /** Column visibility menu. Default true. */
  columnToggle?: boolean
  /** Rows per page; 0 disables pagination. Default 50. */
  pageSize?: number
  initialSorting?: SortingState
  initialVisibility?: VisibilityState
  /** Max height of the scroll container (header sticks inside). Default "70vh". */
  maxHeight?: string
  /** Compact rows (default true). */
  dense?: boolean
  /** Fit columns to available width; stack cells on small screens. */
  fitWidth?: boolean
  onRowClick?: (row: T) => void
  getRowId?: (row: T, index: number) => string
  emptyMessage?: ReactNode
  /** Extra controls rendered in the toolbar, left of the column menu. */
  toolbar?: ReactNode
  className?: string
}

/** String headers get glossary hover text (full stat name); custom header renderers are left alone. */
function headerContent<T>(header: Header<T, unknown>): ReactNode {
  const def = header.column.columnDef.header
  if (typeof def === "string") return <StatLabel statKey={header.column.id} label={def} />
  return flexRender(def, header.getContext())
}

function columnLabel<T>(column: Column<T, unknown>): string {
  const header = column.columnDef.header
  return column.columnDef.meta?.label ?? (typeof header === "string" ? header : column.id)
}

export function DataTable<T>({
  columns,
  data,
  searchable = true,
  searchPlaceholder = "Search…",
  columnToggle = true,
  pageSize = 50,
  initialSorting = [],
  initialVisibility = {},
  maxHeight = "70vh",
  dense = true,
  fitWidth = false,
  onRowClick,
  getRowId,
  emptyMessage = "No results.",
  toolbar,
  className,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting)
  const [globalFilter, setGlobalFilter] = useState("")
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>(initialVisibility)
  const paginate = pageSize > 0

  // oxlint-disable-next-line react/incompatible-library -- TanStack Table is fine without React Compiler
  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter, columnVisibility },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    ...(paginate ? { getPaginationRowModel: getPaginationRowModel() } : {}),
    initialState: { pagination: { pageSize: paginate ? pageSize : Number.MAX_SAFE_INTEGER } },
    getRowId,
    globalFilterFn: "includesString",
  })

  const firstRow = data[0] as Record<string, unknown> | undefined
  const isNumeric = (column: Column<T, unknown>) => {
    const meta = column.columnDef.meta?.numeric
    if (meta !== undefined) return meta
    return firstRow !== undefined && typeof firstRow[column.id] === "number"
  }

  const rows = table.getRowModel().rows
  const filteredCount = table.getFilteredRowModel().rows.length
  const { pageIndex } = table.getState().pagination
  const cellPad = dense ? "px-2.5 py-1" : "px-3 py-2.5"
  const showToolbar = searchable || columnToggle || toolbar

  return (
    <div className={cn("flex flex-col gap-3", fitWidth && "table-fit", className)}>
      {showToolbar && (
        <div className="flex flex-wrap items-center gap-2">
          {searchable && (
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={globalFilter}
                onChange={(e) => setGlobalFilter(e.target.value)}
                placeholder={searchPlaceholder}
                className="h-8 pl-8"
              />
            </div>
          )}
          <div className="ml-auto flex max-w-full flex-wrap items-center gap-2">
            {toolbar}
            {columnToggle && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline" size="sm">
                    <Columns3 />
                    Columns
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="max-h-80 w-48 overflow-y-auto">
                  <DropdownMenuLabel>Toggle columns</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  {table
                    .getAllLeafColumns()
                    .filter((c) => c.getCanHide())
                    .map((column) => (
                      <DropdownMenuCheckboxItem
                        key={column.id}
                        checked={column.getIsVisible()}
                        onCheckedChange={(v) => column.toggleVisibility(!!v)}
                        onSelect={(e) => e.preventDefault()}
                      >
                        {columnLabel(column)}
                      </DropdownMenuCheckboxItem>
                    ))}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </div>
        </div>
      )}

      <div className="overflow-auto rounded-lg border" style={{ maxHeight }}>
        <table className="w-full caption-bottom text-sm">
          <thead className="sticky top-0 z-10 bg-muted shadow-[inset_0_-1px_0_var(--border)]">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id} className="border-b">
                {group.headers.map((header) => {
                  const numeric = isNumeric(header.column)
                  const sorted = header.column.getIsSorted()
                  const canSort = header.column.getCanSort()
                  return (
                    <th
                      key={header.id}
                      colSpan={header.colSpan}
                      aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined}
                      className={cn(
                        "h-9 text-xs font-medium whitespace-nowrap text-muted-foreground",
                        cellPad,
                        numeric ? "text-right" : "text-left",
                        header.column.columnDef.meta?.className,
                      )}
                    >
                      {header.isPlaceholder ? null : canSort ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className={cn(
                            "inline-flex items-center gap-1 select-none hover:text-foreground",
                            numeric && "flex-row-reverse",
                            sorted && "text-foreground",
                          )}
                        >
                          {headerContent(header)}
                          {sorted === "asc" ? (
                            <ArrowUp className="size-3" />
                          ) : sorted === "desc" ? (
                            <ArrowDown className="size-3" />
                          ) : (
                            <span className="size-3" />
                          )}
                        </button>
                      ) : (
                        headerContent(header)
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={table.getVisibleLeafColumns().length} className="h-24 text-center text-muted-foreground">
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                  className={cn(
                    "border-b transition-colors last:border-0 hover:bg-muted/50",
                    onRowClick && "cursor-pointer",
                  )}
                >
                  {row.getVisibleCells().map((cell) => (
                    <td
                      key={cell.id}
                      data-label={columnLabel(cell.column)}
                      style={cell.column.columnDef.meta?.cellStyle?.(cell.getValue())}
                      className={cn(
                        "whitespace-nowrap",
                        cellPad,
                        isNumeric(cell.column) && "tabular text-right",
                        cell.column.columnDef.meta?.className,
                      )}
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {paginate && (
        <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span className="tabular">
            {fmtInt(filteredCount)} {filteredCount === 1 ? "row" : "rows"}
          </span>
          {table.getPageCount() > 1 && (
            <div className="flex items-center gap-2">
              <span className="tabular">
                Page {pageIndex + 1} of {table.getPageCount()}
              </span>
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Previous page"
                onClick={() => table.previousPage()}
                disabled={!table.getCanPreviousPage()}
              >
                <ChevronLeft />
              </Button>
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Next page"
                onClick={() => table.nextPage()}
                disabled={!table.getCanNextPage()}
              >
                <ChevronRight />
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
