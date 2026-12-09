import { PlayerProfileLink } from "./PlayerProfileLink"
import { Fragment, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { ArrowDown, ArrowUp, ChevronDown } from "lucide-react"

export type QueryColumn<T> = {
  key: string
  label: string
  group?: string
  shortLabel?: string
  value: (row: T) => string | number | null | undefined
  render?: (row: T) => ReactNode
  numeric?: boolean
  title?: string
}

/** Keep expansion keyed by player identity while independently sorting visible rows. */
export function QueryResultsTable<T>({ rows, columns, getId, getName, getPlayerHref, renderExpanded, rowLabel = "players" }: {
  rows: T[]
  rowLabel?: string
  columns: QueryColumn<T>[]
  getId: (row: T) => string
  getName: (row: T) => string
  getPlayerHref?: (row: T) => string
  renderExpanded: (row: T) => ReactNode
}) {
  const [sort, setSort] = useState<{ key: string; descending: boolean } | null>(null)
  const [pageSize, setPageSize] = useState(25)
  const [pagination, setPagination] = useState({ rowsKey: "", index: 0 })
  const rowsKey = JSON.stringify(rows.map(getId))
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize))
  const pageIndex = pagination.rowsKey === rowsKey ? Math.min(pagination.index, pageCount - 1) : 0
  const setPage = (index: number) => setPagination({ rowsKey, index })
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set())
  const column = columns.find(column => column.key === sort?.key)
  const sorted = column ? [...rows].sort((a, b) => {
    const av = column.value(a), bv = column.value(b)
    // Unavailable medians/grades always stay last, including descending sorts.
    if (av == null || av === "") return bv == null || bv === "" ? 0 : 1
    if (bv == null || bv === "") return -1
    const order = typeof av === "number" && typeof bv === "number" ? av - bv : String(av).localeCompare(String(bv), undefined, { numeric: true })
    return sort?.descending ? -order : order
  }) : rows
  const pageRows = sorted.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize)
  function toggle(id: string) {
    setExpanded(previous => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }
  const weight = (key: string) => key === "name" ? 2.8 : key.startsWith("price-") ? 1.3 : key === "rank" || key === "position" ? 0.7 : 1
  const totalWeight = columns.reduce((total, column) => total + weight(column.key), 0)
  const grouped = columns.some(column => column.group)
  const wide = grouped || columns.filter(column => column.key.startsWith("price-")).length >= 10
  const groups: { label: string; columns: QueryColumn<T>[] }[] = []
  for (const column of columns) {
    const last = groups.at(-1)
    if (column.group && last?.label === column.group) last.columns.push(column)
    else groups.push({ label: column.group ?? "", columns: [column] })
  }
  function heading(column: QueryColumn<T>, rowSpan = 1) {
    const active = sort?.key === column.key
    const Icon = active && sort.descending ? ArrowDown : ArrowUp
    const label = column.group ? `${column.group} ${column.label}` : column.label
    return <th key={column.key} scope="col" rowSpan={rowSpan} aria-sort={active ? sort.descending ? "descending" : "ascending" : "none"} className="px-1 py-2 font-medium text-muted-foreground [overflow-wrap:anywhere]">
      <button type="button" aria-label={label} title={column.title ?? label} className={`relative flex w-full min-w-0 flex-wrap items-center gap-0.5 rounded-sm py-1 hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary ${column.numeric ? "justify-end" : ""}`} onClick={() => { setSort({ key: column.key, descending: active ? !sort.descending : !!column.numeric && column.key !== "rank" }); setPage(0) }}>
        <span className="min-w-0">{column.shortLabel ?? column.label}</span>{active && <Icon className="size-2.5 shrink-0" />}
      </button>
    </th>
  }
  return <div className="w-full min-w-0 rounded-lg border" role="region" aria-label="Sortable query results" tabIndex={0}>
    <div className={wide ? "overflow-x-auto" : undefined}>
    <table style={wide ? { minWidth: "60rem" } : undefined} className="w-full table-fixed text-left text-[11px] leading-tight sm:text-xs">
      <colgroup><col style={{ width: "1.5rem" }} />{columns.map(column => <col key={column.key} style={{ width: `calc((100% - 1.5rem) * ${weight(column.key) / totalWeight})` }} />)}</colgroup>
      <caption className="sr-only">Query results. Sort by column headings; expand a row to view matching listings.</caption>
      <thead className="border-b bg-muted/70">
        <tr><th scope="col" rowSpan={grouped ? 2 : 1} className="px-0.5"><span className="sr-only">Expand row</span></th>
          {groups.map((group, index) => group.label
            ? <th key={`${group.label}-${index}`} scope="colgroup" colSpan={group.columns.length} className="border-b px-1 py-2 text-center font-medium text-muted-foreground">{group.label}</th>
            : heading(group.columns[0], grouped ? 2 : 1))}
        </tr>
        {grouped && <tr>{columns.filter(column => column.group).map(column => heading(column))}</tr>}
      </thead>
      <tbody>{pageRows.map(row => {
        const id = getId(row), open = expanded.has(id), detailId = `query-player-${encodeURIComponent(id)}`
        return <Fragment key={id}>
          <tr className={`h-10 cursor-pointer border-b last:border-b-0 hover:bg-muted/40 ${open ? "bg-muted/30" : ""}`} onClick={() => toggle(id)}>
            <td className="px-0.5"><button type="button" aria-label={`${open ? "Collapse" : "Expand"} ${getName(row)}`} aria-expanded={open} aria-controls={detailId} onClick={event => { event.stopPropagation(); toggle(id) }} className="flex h-8 w-5 items-center justify-center rounded hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary"><ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} /></button></td>
            {columns.map(column => <td key={column.key} title={String(column.value(row) ?? "")} className={`overflow-hidden text-ellipsis whitespace-nowrap px-1 py-2 align-middle ${column.numeric ? "text-right tabular-nums" : ""} ${column.key === "name" ? "font-semibold" : ""}`}>{column.key === "name" && getPlayerHref ? <PlayerProfileLink href={getPlayerHref(row)} name={getName(row)} /> : column.render ? column.render(row) : column.value(row) ?? "—"}</td>)}
          </tr>
          {open && <tr className="border-b bg-card"><td colSpan={columns.length + 1} id={detailId}><div style={wide ? { maxWidth: "calc(100vw - 3rem)", position: "sticky", left: 0 } : undefined}>{renderExpanded(row)}</div></td></tr>}
        </Fragment>
      })}</tbody>
    </table>
    </div>
    <nav aria-label="Results pagination" className="flex flex-wrap items-center justify-between gap-3 border-t px-3 py-2 text-xs">
      <label className="flex items-center gap-2 text-muted-foreground">Rows per page
        <select aria-label="Rows per page" className="h-8 rounded-md border bg-background px-2 text-foreground" value={pageSize} onChange={event => { setPageSize(Number(event.target.value)); setPage(0) }}>
          {[25, 50, 100].map(size => <option key={size} value={size}>{size}</option>)}
        </select>
      </label>
      <span role="status" className="text-muted-foreground">{rows.length ? pageIndex * pageSize + 1 : 0}–{Math.min((pageIndex + 1) * pageSize, rows.length)} of {rows.length} {rowLabel}</span>
      <div className="flex flex-wrap items-center gap-1">
        <Button variant="ghost" size="sm" disabled={pageIndex === 0} onClick={() => setPage(0)}>First</Button>
        <Button variant="outline" size="sm" disabled={pageIndex === 0} onClick={() => setPage(pageIndex - 1)}>Previous</Button>
        <span className="px-2 tabular-nums">{pageIndex + 1} / {pageCount}</span>
        <Button variant="outline" size="sm" disabled={pageIndex === pageCount - 1} onClick={() => setPage(pageIndex + 1)}>Next</Button>
        <Button variant="ghost" size="sm" disabled={pageIndex === pageCount - 1} onClick={() => setPage(pageCount - 1)}>Last</Button>
      </div>
    </nav>
  </div>
}

/** Sort future/projected tool grades numerically, preserving plus-grade ordering. */
export function numericGrade(value: unknown): number | null {
  const grade = String(value ?? "").split("/").at(-1)?.trim() ?? ""
  if (!/^\d+(?:\.\d+)?\+?$/.test(grade)) return null
  return Number.parseFloat(grade) + (grade.endsWith("+") ? 0.5 : 0)
}
