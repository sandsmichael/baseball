import type { ColumnDef } from "@tanstack/react-table"
import { CheckCircle2, ChevronRight, Clock, Database, HardDrive, Layers, Loader2, RefreshCw, XCircle } from "lucide-react"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useNavigate } from "react-router"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import { StatCard } from "@/components/data/StatCard"
import { PageHeader } from "@/components/layout/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { errorText } from "@/lib/api"
import { cn, fmtInt } from "@/lib/utils"
import {
  useDataStatus,
  useJobs,
  useProjectionSystems,
  useRefresh,
  type DatasetStatus,
  type JobStatus,
  type RefreshJob,
} from "../api"
import { Field } from "../components/controls"
import { fmtBytes, fmtRelative } from "../lib"

const datasetHref = (d: DatasetStatus) => `/research/data/${d.source}/${d.dataset}`

const statusColumns: ColumnDef<DatasetStatus, unknown>[] = [
  { accessorKey: "source", header: "Source", cell: ({ getValue }) => <Badge variant="secondary">{String(getValue())}</Badge> },
  {
    accessorKey: "dataset",
    header: "Dataset",
    cell: ({ row }) => (
      <Link
        to={datasetHref(row.original)}
        className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
        onClick={(e) => e.stopPropagation()}
      >
        {row.original.dataset}
        <ChevronRight className="size-3.5 opacity-60" />
      </Link>
    ),
  },
  {
    id: "coverage",
    header: "Coverage",
    accessorFn: (r) => (r.min_key === r.max_key ? r.min_key : `${r.min_key} – ${r.max_key}`),
    meta: { numeric: false },
    cell: ({ getValue }) => <span className="tabular">{String(getValue() ?? "—")}</span>,
  },
  { accessorKey: "files", header: "Files", meta: { numeric: true }, cell: ({ getValue }) => fmtInt(getValue() as number) },
  { accessorKey: "rows", header: "Rows", meta: { numeric: true }, cell: ({ getValue }) => fmtInt(getValue() as number) },
  {
    accessorKey: "bytes",
    header: "Size",
    meta: { numeric: true },
    cell: ({ getValue }) => fmtBytes(getValue() as number),
  },
  {
    accessorKey: "last_updated",
    header: "Updated",
    meta: { numeric: true },
    sortDescFirst: true,
    cell: ({ getValue }) => {
      const v = getValue() as string | null
      return v ? (
        <Tooltip>
          <TooltipTrigger className="tabular">{fmtRelative(v)}</TooltipTrigger>
          <TooltipContent>{new Date(v).toLocaleString()}</TooltipContent>
        </Tooltip>
      ) : (
        "—"
      )
    },
  },
]

export default function DataStatusPage() {
  const status = useDataStatus()
  const jobs = useJobs()
  const navigate = useNavigate()

  // When a job finishes, the manifest has changed.
  const running = jobs.data?.jobs.filter((j) => j.status === "queued" || j.status === "running").length ?? 0
  const prevRunning = useRef(running)
  const { refetch } = status
  useEffect(() => {
    if (prevRunning.current > running) void refetch()
    prevRunning.current = running
  }, [running, refetch])

  return (
    <>
      <PageHeader
        title="Data"
        description="Local data store coverage and freshness. Completed seasons are permanent; the current season re-fetches after 12h."
        actions={
          <Button variant="outline" size="sm" onClick={() => void status.refetch()} disabled={status.isFetching}>
            <RefreshCw className={cn(status.isFetching && "animate-spin")} />
            Reload
          </Button>
        }
      />

      {status.isPending ? (
        <LoadingState variant="cards" className="mb-6" />
      ) : status.data ? (
        <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatCard label="Store size" value={fmtBytes(status.data.total_bytes)} icon={HardDrive} />
          <StatCard label="Files" value={fmtInt(status.data.total_files)} icon={Layers} />
          <StatCard
            label="Datasets"
            value={fmtInt(status.data.datasets.length)}
            hint={`${new Set(status.data.datasets.map((d) => d.source)).size} sources`}
            icon={Database}
          />
          <StatCard
            label="Rows"
            value={fmtInt(status.data.datasets.reduce((n, d) => n + d.rows, 0))}
            hint="across all datasets"
            icon={Database}
          />
        </div>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section className="min-w-0">
          <div className="mb-3 flex items-baseline justify-between gap-2">
            <h2 className="text-sm font-semibold">Store contents</h2>
            <span className="text-xs text-muted-foreground">Click a dataset to browse its rows</span>
          </div>
          {status.isError && !status.data ? (
            <ErrorState error={status.error} title="Couldn't load store status" onRetry={() => void status.refetch()} />
          ) : status.isPending ? (
            <LoadingState variant="table" count={12} />
          ) : (
            <DataTable
              columns={statusColumns}
              data={status.data.datasets}
              pageSize={0}
              maxHeight="none"
              searchPlaceholder="Filter datasets…"
              getRowId={(r) => `${r.source}/${r.dataset}`}
              onRowClick={(r) => void navigate(datasetHref(r))}
              emptyMessage="The store is empty."
            />
          )}
        </section>

        <aside className="flex min-w-0 flex-col gap-6">
          <RefreshForm refreshable={status.data?.refreshable ?? []} />
          <JobsList jobs={jobs.data?.jobs} error={jobs.error} loading={jobs.isPending} onRetry={() => void jobs.refetch()} />
        </aside>
      </div>
    </>
  )
}

const NEEDS_SEASON = (d: string) => d !== "projections"

function RefreshForm({ refreshable }: { refreshable: string[] }) {
  const [dataset, setDataset] = useState("")
  const [seasons, setSeasons] = useState("")
  const [system, setSystem] = useState("all")
  const systems = useProjectionSystems()
  const refresh = useRefresh()
  const seasonsValid = seasons.trim() === "" || /^\d{4}(\s*-\s*\d{4})?$|^\d{4}(\s*,\s*\d{4})+$/.test(seasons.trim())

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!dataset || !seasonsValid) return
    const s = seasons.trim().replace(/\s/g, "")
    refresh.mutate({
      dataset,
      ...(s && NEEDS_SEASON(dataset) ? { seasons: s.includes(",") ? s.split(",").map(Number) : s } : {}),
      ...(dataset === "projections" && system !== "all" ? { system } : {}),
    })
  }

  return (
    <Card className="gap-4 py-4">
      <CardHeader className="px-4">
        <CardTitle className="text-sm">Refresh data</CardTitle>
        <CardDescription className="text-xs">
          Force re-fetch from the source in the background (1s pause between fetches).
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4">
        <form onSubmit={submit} className="flex flex-col gap-3">
          <Field label="Dataset">
            <Select value={dataset} onValueChange={setDataset}>
              <SelectTrigger className="w-full" aria-label="Dataset">
                <SelectValue placeholder="Choose a dataset" />
              </SelectTrigger>
              <SelectContent className="max-h-72">
                {refreshable.map((d) => (
                  <SelectItem key={d} value={d}>
                    {d}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          {dataset === "projections" ? (
            <Field label="System">
              <Select value={system} onValueChange={setSystem}>
                <SelectTrigger className="w-full" aria-label="Projection system">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All in-season systems</SelectItem>
                  {(systems.data?.systems ?? []).map((s) => (
                    <SelectItem key={s.key} value={s.key}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          ) : (
            <Field label="Seasons">
              <Input
                value={seasons}
                onChange={(e) => setSeasons(e.target.value)}
                placeholder="Current season — or 2024, 2020-2024, 2022,2024"
                aria-label="Seasons"
                aria-invalid={!seasonsValid}
                className="tabular"
              />
            </Field>
          )}
          <Button type="submit" disabled={!dataset || !seasonsValid || refresh.isPending}>
            {refresh.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}
            Queue refresh
          </Button>
          {refresh.isError && <p className="text-xs text-destructive">{errorText(refresh.error)}</p>}
          {refresh.isSuccess && (
            <p className="text-xs text-muted-foreground">
              Job #{refresh.data.id} queued ({refresh.data.dataset} {refresh.data.seasons ?? ""}).
            </p>
          )}
        </form>
      </CardContent>
    </Card>
  )
}

const JOB_STYLE: Record<JobStatus, { icon: typeof Clock; cls: string; label: string }> = {
  queued: { icon: Clock, cls: "text-muted-foreground", label: "Queued" },
  running: { icon: Loader2, cls: "text-primary [&_svg]:animate-spin", label: "Running" },
  done: { icon: CheckCircle2, cls: "text-emerald-700 dark:text-emerald-400", label: "Done" },
  error: { icon: XCircle, cls: "text-destructive", label: "Error" },
}

function duration(job: RefreshJob): string | null {
  if (!job.started) return null
  const end = job.finished ? new Date(job.finished).getTime() : Date.now()
  const s = (end - new Date(job.started).getTime()) / 1000
  return s < 60 ? `${s.toFixed(1)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
}

function JobsList({
  jobs,
  error,
  loading,
  onRetry,
}: {
  jobs: RefreshJob[] | undefined
  error: unknown
  loading: boolean
  onRetry: () => void
}) {
  const list = jobs ?? []
  return (
    <section>
      <h2 className="mb-3 text-sm font-semibold">Recent jobs</h2>
      {loading ? (
        <LoadingState variant="table" count={3} />
      ) : error && !jobs ? (
        <ErrorState error={error} title="Couldn't load jobs" onRetry={onRetry} />
      ) : list.length === 0 ? (
        <EmptyState
          icon={Clock}
          title="No jobs yet"
          description="Refresh jobs appear here. They are kept in memory and cleared when the API restarts."
          className="py-8"
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {list.map((job) => {
            const style = JOB_STYLE[job.status]
            const Icon = style.icon
            const ok = job.results.filter((r) => r.status === "ok").length
            const failed = job.results.filter((r) => r.status !== "ok")
            return (
              <li key={job.id} className="rounded-lg border px-3 py-2.5 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-medium">{job.dataset}</span>
                    {(job.seasons || job.system) && (
                      <span className="ml-1.5 text-muted-foreground tabular">
                        {[job.seasons, job.system].filter(Boolean).join(" · ")}
                      </span>
                    )}
                  </div>
                  <span className={cn("inline-flex shrink-0 items-center gap-1 text-xs font-medium", style.cls)}>
                    <Icon className="size-3.5" />
                    {style.label}
                  </span>
                </div>
                <div className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted-foreground tabular">
                  <span>#{job.id}</span>
                  <span>{fmtRelative(job.created)}</span>
                  {duration(job) && <span>{duration(job)}</span>}
                  {job.results.length > 0 && (
                    <span>
                      {ok}/{job.results.length} ok · {fmtInt(job.results.reduce((n, r) => n + (r.rows ?? 0), 0))} rows
                    </span>
                  )}
                </div>
                {(job.error || failed.length > 0) && (
                  <div className="mt-1 text-xs break-words text-destructive">
                    {job.error ?? failed.map((r) => `${r.season ?? ""} ${r.error ?? r.status}`).join("; ")}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
