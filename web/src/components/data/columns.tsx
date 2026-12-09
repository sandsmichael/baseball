import type { ColumnDef, RowData } from "@tanstack/react-table"
import type { CSSProperties, ReactNode } from "react"
import { heatmapRange, heatmapStyle, type HeatmapScale } from "./heatmap"
import { Link } from "react-router"
import { DASH, cn, fmtInt, fmtNum, fmtPct, fmtRate } from "@/lib/utils"

/** `format` values used by the API's table column metadata (see docs/API.md). */
export type ColumnFormat = "int" | "rate" | "pct" | "dec1" | "dec2" | "str"

/** One entry of a table response's `columns` list. */
export interface ApiColumn {
  key: string
  label?: string
  format?: ColumnFormat | string
  scale?: HeatmapScale
}

/** The shared table response shape: `{columns, rows, ...metadata}`. */
export interface TableResponse<R = Record<string, unknown>> {
  columns: ApiColumn[]
  rows: R[]
  cached_age?: number
}

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** API format of the column (set by `columnsFromMeta`). */
    format?: ColumnFormat
    cellStyle?: (value: unknown) => CSSProperties | undefined
  }
}

const FORMATS = new Set<string>(["int", "rate", "pct", "dec1", "dec2", "str"])

export const normalizeFormat = (format: string | undefined): ColumnFormat =>
  format && FORMATS.has(format) ? (format as ColumnFormat) : "str"

/** Render one value according to its API `format`. Nulls render as an em dash. */
export function formatValue(value: unknown, format: ColumnFormat | string | undefined): string {
  if (value === null || value === undefined || value === "") return DASH
  const f = normalizeFormat(format)
  if (f === "str" || typeof value !== "number") return String(value)
  const digits = DIGITS[f]
  // Round first so tiny negatives don't render as "-0.0".
  const v = Math.round(value * 10 ** digits) / 10 ** digits || 0
  switch (f) {
    case "int":
      return fmtInt(v)
    case "rate":
      return fmtRate(v)
    case "pct":
      return fmtPct(v)
    case "dec1":
      return fmtNum(v, 1)
    case "dec2":
      return fmtNum(v, 2)
  }
}

const DIGITS: Record<Exclude<ColumnFormat, "str">, number> = { int: 0, rate: 3, pct: 3, dec1: 1, dec2: 2 }

/** Year-like keys render without a thousands separator. */
const YEAR_KEYS = new Set(["Season", "season", "Year", "year", "yearID"])

type Row = Record<string, unknown>

export interface ColumnsFromMetaOptions<R extends Row> {
  /** Make a column's cells links: `{ Name: (row) => row.IDfg ? `/research/players/${row.IDfg}` : null }`. */
  /** Adapt score colors to these rows, centered on each column’s median. */
  heatmapRows?: R[]
  links?: Partial<Record<string, (row: R) => string | null | undefined>>
  /** Keys to pin to the left edge while scrolling horizontally (usually the name column). */
  sticky?: string[]
  /** Keys to drop. */
  exclude?: string[]
  /** Per-key overrides merged into the generated ColumnDef (e.g. a custom `cell`). */
  overrides?: Partial<Record<string, Partial<ColumnDef<R, unknown>>>>
  /** Custom cell renderer for every column; return `undefined` to fall back to the default. */
  renderCell?: (value: unknown, row: R, column: ApiColumn) => ReactNode | undefined
}

const STICKY = "sticky left-0 z-[1] [td&]:bg-background [th&]:bg-muted shadow-[inset_-1px_0_0_var(--border)]"

/**
 * Turn API column metadata into TanStack ColumnDefs: label headers, per-`format` rendering,
 * right-aligned tabular numbers, numeric columns sort descending first, nulls always sort last.
 */
export function columnsFromMeta<R extends Row = Row>(
  columns: ApiColumn[],
  opts: ColumnsFromMetaOptions<R> = {},
): ColumnDef<R, unknown>[] {
  const { links = {}, sticky = [], exclude = [], overrides = {}, renderCell, heatmapRows } = opts
  return columns
    .filter((c) => !exclude.includes(c.key))
    .map((col): ColumnDef<R, unknown> => {
      const format = normalizeFormat(col.format)
      const numeric = format !== "str"
      const link = links[col.key]
      const isRank = /(?:^|_)rank$/i.test(col.key)
      const scale = isRank ? undefined : col.scale ?? (
        col.label?.endsWith(" %ile") || /^(points_)?percentile_/.test(col.key) || /^(h2h|roto|points)_value$/.test(col.key)
          ? "percentile"
          : col.label?.endsWith(" z") || /^(points_)?z_/.test(col.key) || col.key.endsWith("_zscore")
            ? "zscore" : undefined
      )
      const range = scale && heatmapRows ? heatmapRange(heatmapRows.map(row => row[col.key])) : undefined
      return {
        id: col.key,
        // `?? undefined` so TanStack's sortUndefined puts nulls last.
        accessorFn: (row) => row[col.key] ?? undefined,
        header: col.label ?? col.key,
        sortDescFirst: numeric,
        sortUndefined: "last",
        meta: {
          numeric,
          format,
          cellStyle: (value) => heatmapStyle(value, scale, range),
          label: col.label ?? col.key,
          className: cn(sticky.includes(col.key) && STICKY),
        },
        cell: ({ row, getValue }) => {
          const value = getValue()
          const custom = renderCell?.(value, row.original, col)
          if (custom !== undefined) return custom
          const text = YEAR_KEYS.has(col.key) && typeof value === "number" ? String(value) : formatValue(value, format)
          const to = link?.(row.original)
          if (to && value != null) {
            return (
              <Link to={to} className="font-medium text-primary hover:underline" onClick={(e) => e.stopPropagation()}>
                {text}
              </Link>
            )
          }
          return text
        },
        ...overrides[col.key],
      }
    })
}
