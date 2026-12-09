import { ChevronLeft, Clock, Columns3, FileStack, HardDrive, Rows3, X } from "lucide-react"
import { Link, useParams, useSearchParams } from "react-router"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import { ServerDataTable, type ServerSort } from "@/components/data/ServerDataTable"
import { PageHeader } from "@/components/layout/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { fmtInt } from "@/lib/utils"
import { useDatasetRows } from "../api"
import { Field } from "../components/controls"
import { fmtBytes, fmtRelative } from "../lib"

const DEFAULT_PAGE_SIZE = 25

function parseFilters(raw: string | null): Record<string, string> {
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : {}
    return parsed && typeof parsed === "object" ? (parsed as Record<string, string>) : {}
  } catch {
    return {}
  }
}

/** Browse one stored dataset's raw rows: file picker, server-side search/filter/sort/paging, all in the URL. */
export default function DatasetExplorerPage() {
  const { source = "", dataset = "" } = useParams()
  const [params, setParams] = useSearchParams()

  const key = params.get("key") ?? undefined
  const page = Number(params.get("page") ?? 0)
  const pageSize = Number(params.get("size") ?? DEFAULT_PAGE_SIZE)
  const q = params.get("q") ?? ""
  const filters = parseFilters(params.get("f"))
  const sortId = params.get("sort")
  const sort: ServerSort | null = sortId ? { id: sortId, desc: params.get("desc") === "1" } : null

  /** Patch URL params; anything that changes the result set returns to the first page. */
  const update = (patch: Record<string, string | null>, resetPage = true) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(patch)) {
          if (v === null || v === "") next.delete(k)
          else next.set(k, v)
        }
        if (resetPage) next.delete("page")
        return next
      },
      { replace: true },
    )

  const rows = useDatasetRows(source, dataset, {
    key,
    q,
    filters,
    sort: sort?.id,
    desc: sort?.desc,
    page,
    pageSize,
  })
  const data = rows.data
  const file = data?.keys.find((k) => k.key === data.key)
  const activeFilters = Object.keys(filters).length + (q ? 1 : 0)

  return (
    <>
      <PageHeader
        eyebrow={
          <Link to="/research/data" className="inline-flex items-center gap-0.5 hover:text-foreground">
            <ChevronLeft className="size-3.5" />
            Data
          </Link>
        }
        title={
          <span className="flex items-center gap-2">
            {dataset}
            <Badge variant="secondary" className="font-normal">
              {source}
            </Badge>
          </span>
        }
        description="Raw stored rows. Click a header to sort; type in the boxes under the headers to filter."
        actions={
          data && (
            <Field label="File">
              <Select value={data.key} onValueChange={(v) => update({ key: v, sort: null, desc: null, f: null })}>
                <SelectTrigger className="w-56" aria-label="File">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="max-h-80">
                  {data.keys.map((k) => (
                    <SelectItem key={k.key} value={k.key}>
                      <span className="tabular">{k.key}</span>
                      <span className="ml-auto pl-3 text-xs text-muted-foreground tabular">{fmtInt(k.rows)} rows</span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          )
        }
      />

      {rows.isError && !data ? (
        <ErrorState error={rows.error} title="Couldn't load this dataset" onRetry={() => void rows.refetch()} />
      ) : !data ? (
        <LoadingState variant="table" count={12} />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
            <Meta icon={Rows3} label={`${fmtInt(data.total)} rows`} />
            <Meta icon={Columns3} label={`${fmtInt(data.columns.length)} columns`} />
            {file && <Meta icon={HardDrive} label={fmtBytes(file.bytes)} />}
            {file && <Meta icon={Clock} label={`updated ${fmtRelative(file.updated)}`} />}
            <Meta icon={FileStack} label={`${fmtInt(data.keys.length)} ${data.keys.length === 1 ? "file" : "files"}`} />
          </div>
          {rows.isError && (
            <ErrorState error={rows.error} title="Query failed" onRetry={() => void rows.refetch()} className="mb-4" />
          )}
          <ServerDataTable
            columns={data.columns}
            rows={data.rows}
            total={data.total}
            filtered={data.filtered}
            page={data.page}
            pageSize={data.page_size}
            sort={sort}
            filters={filters}
            search={q}
            fetching={rows.isFetching}
            onPageChange={(p) => update({ page: p ? String(p) : null }, false)}
            onPageSizeChange={(s) => update({ size: s === DEFAULT_PAGE_SIZE ? null : String(s) })}
            onSortChange={(s) => update({ sort: s?.id ?? null, desc: s?.desc ? "1" : null })}
            onFiltersChange={(f) => update({ f: Object.keys(f).length ? JSON.stringify(f) : null })}
            onSearchChange={(s) => update({ q: s || null })}
            toolbar={
              activeFilters > 0 && (
                <Button variant="ghost" size="sm" onClick={() => update({ f: null, q: null })}>
                  <X />
                  Clear {activeFilters} {activeFilters === 1 ? "filter" : "filters"}
                </Button>
              )
            }
          />
        </>
      )}
    </>
  )
}

function Meta({ icon: Icon, label }: { icon: typeof Rows3; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 tabular">
      <Icon className="size-3.5" />
      {label}
    </span>
  )
}
