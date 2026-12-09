import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Columns3,
  Loader2,
  Search,
} from "lucide-react"
import { memo, useEffect, useMemo, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useDebounced } from "@/lib/hooks"
import { cn, DASH, fmtInt } from "@/lib/utils"
import { StatLabel } from "./StatLabel"

export type ColumnDtype = "int" | "float" | "str" | "bool" | "datetime"

export interface ServerColumn {
  key: string
  dtype: ColumnDtype
}

export interface ServerSort {
  id: string
  desc: boolean
}

type Row = Record<string, unknown>
/** Column key → hidden (false) or shown (true / absent). */
type VisibilityState = Record<string, boolean>

export interface ServerDataTableProps {
  columns: ServerColumn[]
  rows: Row[]
  /** Rows in the whole dataset, and after filtering. */
  total: number
  filtered: number
  page: number
  pageSize: number
  pageSizes?: number[]
  sort: ServerSort | null
  filters: Record<string, string>
  search: string
  onPageChange: (page: number) => void
  onPageSizeChange: (size: number) => void
  onSortChange: (sort: ServerSort | null) => void
  /** Called (debounced) with the full filter map whenever a column filter changes. */
  onFiltersChange: (filters: Record<string, string>) => void
  onSearchChange: (search: string) => void
  /** Show a spinner while a new page loads (previous rows stay visible). */
  fetching?: boolean
  maxHeight?: string
  toolbar?: ReactNode
  className?: string
}

const isNumeric = (dtype: ColumnDtype) => dtype === "int" || dtype === "float"

const FILTER_HINT: Record<ColumnDtype, string> = {
  int: ">10, 5..20",
  float: ">0.3, <=1",
  str: "contains…",
  bool: "true / false",
  datetime: "contains…",
}

/** Raw value display: no thousands separators (ids, seasons), floats trimmed to 4 places. */
function formatRaw(value: unknown, dtype: ColumnDtype): ReactNode {
  if (value === null || value === undefined || value === "") return <span className="text-muted-foreground/60">{DASH}</span>
  if (typeof value === "number") return dtype === "int" || Number.isInteger(value) ? String(value) : String(Number(value.toFixed(4)))
  if (typeof value === "boolean") return String(value)
  if (typeof value === "object") return JSON.stringify(value)
  const text = String(value)
  return dtype === "datetime" || /^\d{4}-\d{2}-\d{2}T00:00:00$/.test(text) ? text.replace("T00:00:00", "") : text
}

/**
 * Table whose sorting, filtering and pagination happen on the server. The parent owns all
 * query state (typically in URL params) and passes back one page of ``rows``.
 * Column filters accept the server's expression syntax (see ``api/tabular.py``).
 */
export function ServerDataTable({
  columns,
  rows,
  total,
  filtered,
  page,
  pageSize,
  pageSizes = [25, 50, 100],
  sort,
  filters,
  search,
  onPageChange,
  onPageSizeChange,
  onSortChange,
  onFiltersChange,
  onSearchChange,
  fetching = false,
  maxHeight = "70vh",
  toolbar,
  className,
}: ServerDataTableProps) {
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({})
  const [draftFilters, setDraftFilters] = useState(filters)
  const [draftSearch, setDraftSearch] = useState(search)
  const debouncedFilters = useDebounced(draftFilters, 400)
  const debouncedSearch = useDebounced(draftSearch, 300)

  // Adopt external changes (e.g. "clear filters", back/forward navigation) during render.
  const filtersKey = JSON.stringify(filters)
  const [synced, setSynced] = useState({ filtersKey, search })
  if (synced.filtersKey !== filtersKey || synced.search !== search) {
    setSynced({ filtersKey, search })
    if (synced.filtersKey !== filtersKey) setDraftFilters(filters)
    if (synced.search !== search) setDraftSearch(search)
  }

  useEffect(() => {
    const clean = Object.fromEntries(Object.entries(debouncedFilters).filter(([, v]) => v.trim() !== ""))
    if (JSON.stringify(clean) !== filtersKey) onFiltersChange(clean)
  }, [debouncedFilters]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (debouncedSearch !== search) onSearchChange(debouncedSearch)
  }, [debouncedSearch]) // eslint-disable-line react-hooks/exhaustive-deps

  const dtypes = useMemo(() => Object.fromEntries(columns.map((c) => [c.key, c.dtype])), [columns])
  const visible = useMemo(() => columns.filter((c) => columnVisibility[c.key] !== false), [columns, columnVisibility])

  const pageCount = Math.max(1, Math.ceil(filtered / pageSize))
  const first = filtered === 0 ? 0 : page * pageSize + 1
  const last = Math.min(filtered, (page + 1) * pageSize)

  const toggleSort = (id: string) => {
    if (sort?.id !== id) onSortChange({ id, desc: isNumeric(dtypes[id]) })
    else if (sort.desc === isNumeric(dtypes[id])) onSortChange({ id, desc: !sort.desc })
    else onSortChange(null)
  }

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={draftSearch}
            onChange={(e) => setDraftSearch(e.target.value)}
            placeholder="Search text columns…"
            className="h-8 pl-8"
            aria-label="Search text columns"
          />
        </div>
        {fetching && <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="Loading" />}
        <div className="ml-auto flex items-center gap-2">
          {toolbar}
          <ColumnPicker
            columns={columns}
            visibility={columnVisibility}
            onChange={setColumnVisibility}
            visibleCount={visible.length}
          />
        </div>
      </div>

      <div className={cn("overflow-auto rounded-lg border transition-opacity", fetching && "opacity-70")} style={{ maxHeight }}>
        <table className="w-full caption-bottom text-sm">
          <thead className="sticky top-0 z-10 bg-muted shadow-[inset_0_-1px_0_var(--border)]">
            <tr>
              {visible.map((column) => {
                const numeric = isNumeric(column.dtype)
                const sorted = sort?.id === column.key ? (sort.desc ? "desc" : "asc") : false
                return (
                  <th
                    key={column.key}
                    aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined}
                    className={cn(
                      "h-8 px-2.5 pt-1.5 text-xs font-medium whitespace-nowrap text-muted-foreground",
                      numeric ? "text-right" : "text-left",
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(column.key)}
                      className={cn(
                        "inline-flex items-center gap-1 select-none hover:text-foreground",
                        numeric && "flex-row-reverse",
                        sorted && "text-foreground",
                      )}
                    >
                      <StatLabel statKey={column.key} />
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
            <tr className="border-b">
              {visible.map((column) => (
                <th key={column.key} className="px-1.5 pt-1 pb-1.5 font-normal">
                  <Input
                    value={draftFilters[column.key] ?? ""}
                    onChange={(e) => setDraftFilters((f) => ({ ...f, [column.key]: e.target.value }))}
                    placeholder={FILTER_HINT[column.dtype]}
                    aria-label={`Filter ${column.key}`}
                    className={cn(
                      "h-7 min-w-20 px-2 text-xs placeholder:text-muted-foreground/50",
                      isNumeric(column.dtype) && "text-right",
                      draftFilters[column.key] && "border-primary/60 bg-primary/5",
                    )}
                  />
                </th>
              ))}
            </tr>
          </thead>
          <TableBody rows={rows} columns={visible} />
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
        <div className="flex items-center gap-2">
          <span>Rows per page</span>
          <Select value={String(pageSize)} onValueChange={(v) => onPageSizeChange(Number(v))}>
            <SelectTrigger size="sm" className="h-7 w-[72px] tabular" aria-label="Rows per page">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {pageSizes.map((s) => (
                <SelectItem key={s} value={String(s)} className="tabular">
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <span className="tabular">
          {fmtInt(first)}–{fmtInt(last)} of {fmtInt(filtered)}
          {filtered !== total && <> (filtered from {fmtInt(total)})</>}
        </span>
        <div className="flex items-center gap-1.5">
          <span className="mr-1 tabular">
            Page {fmtInt(page + 1)} of {fmtInt(pageCount)}
          </span>
          <PageButton label="First page" onClick={() => onPageChange(0)} disabled={page === 0}>
            <ChevronsLeft />
          </PageButton>
          <PageButton label="Previous page" onClick={() => onPageChange(page - 1)} disabled={page === 0}>
            <ChevronLeft />
          </PageButton>
          <PageButton label="Next page" onClick={() => onPageChange(page + 1)} disabled={page >= pageCount - 1}>
            <ChevronRight />
          </PageButton>
          <PageButton label="Last page" onClick={() => onPageChange(pageCount - 1)} disabled={page >= pageCount - 1}>
            <ChevronsRight />
          </PageButton>
        </div>
      </div>
    </div>
  )
}

/** Memoized so typing in the filter boxes doesn't re-render thousands of cells. */
const TableBody = memo(function TableBody({ rows, columns }: { rows: Row[]; columns: ServerColumn[] }) {
  return (
    <tbody>
      {rows.length === 0 ? (
        <tr>
          <td colSpan={columns.length || 1} className="h-24 text-center text-muted-foreground">
            No rows match.
          </td>
        </tr>
      ) : (
        rows.map((row, i) => (
          <tr key={i} className="border-b transition-colors last:border-0 hover:bg-muted/50">
            {columns.map((c) => {
              const value = row[c.key]
              return (
                <td
                  key={c.key}
                  title={typeof value === "string" && value.length > 40 ? value : undefined}
                  className={cn(
                    "max-w-[24rem] truncate px-2.5 py-1 whitespace-nowrap",
                    isNumeric(c.dtype) && "tabular text-right",
                  )}
                >
                  {formatRaw(value, c.dtype)}
                </td>
              )
            })}
          </tr>
        ))
      )}
    </tbody>
  )
})

function PageButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string
  onClick: () => void
  disabled: boolean
  children: ReactNode
}) {
  return (
    <Button variant="outline" size="icon-sm" aria-label={label} onClick={onClick} disabled={disabled}>
      {children}
    </Button>
  )
}

/** Column visibility menu with a search box — raw datasets can have 500+ columns. */
function ColumnPicker({
  columns,
  visibility,
  onChange,
  visibleCount,
}: {
  columns: ServerColumn[]
  visibility: VisibilityState
  onChange: (v: VisibilityState) => void
  visibleCount: number
}) {
  const [query, setQuery] = useState("")
  const matches = columns.filter((c) => c.key.toLowerCase().includes(query.toLowerCase()))
  const setAll = (visible: boolean) =>
    onChange({ ...visibility, ...Object.fromEntries(matches.map((c) => [c.key, visible])) })

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          <Columns3 />
          Columns
          <span className="tabular text-muted-foreground">
            {visibleCount}/{columns.length}
          </span>
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 p-0">
        <div className="border-b p-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Find a column…"
            className="h-8"
            aria-label="Find a column"
          />
          <div className="mt-2 flex gap-1.5">
            <Button variant="ghost" size="xs" onClick={() => setAll(true)}>
              Show {query ? "matches" : "all"}
            </Button>
            <Button variant="ghost" size="xs" onClick={() => setAll(false)}>
              Hide {query ? "matches" : "all"}
            </Button>
          </div>
        </div>
        <div className="max-h-72 overflow-y-auto p-1">
          {matches.length === 0 ? (
            <p className="p-3 text-center text-xs text-muted-foreground">No columns match.</p>
          ) : (
            matches.map((c) => {
              const checked = visibility[c.key] !== false
              return (
                <label
                  key={c.key}
                  className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1 text-sm hover:bg-accent"
                >
                  <Checkbox
                    checked={checked}
                    onCheckedChange={(v) => onChange({ ...visibility, [c.key]: v === true })}
                  />
                  <span className="truncate">{c.key}</span>
                  <span className="ml-auto text-[10px] text-muted-foreground uppercase">{c.dtype}</span>
                </label>
              )
            })
          )}
        </div>
      </PopoverContent>
    </Popover>
  )
}
