import { useMemo } from "react"
import { useNavigate, useSearchParams } from "react-router"
import { columnsFromMeta, normalizeFormat, type ApiColumn } from "@/components/data/columns"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { PageHeader } from "@/components/layout/PageHeader"
import { Card } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useSeasons, useStatcast, type Kind, type StatRow } from "../api"
import { PlayerScatter, type ScatterPoint } from "../components/charts"
import { CommitNumberInput, Field, FilterBar, SeasonSelect, Segmented } from "../components/controls"
import { Query } from "../components/Query"
import { statcastPresets } from "../statcastPresets"
import { num, useParam } from "../lib"

const DEFAULT_AXES: Record<Kind, [string, string]> = {
  batting: ["est_woba", "woba"],
  pitching: ["est_woba", "woba"],
}

export default function Statcast() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const seasons = useSeasons()
  const [kindParam] = useParam("kind", "batting")
  const kind: Kind = kindParam === "pitching" ? "pitching" : "batting"
  const [seasonParam, setSeason] = useParam("season", "")
  const [minParam, setMin] = useParam("min", "100")
  const [xParam, setX] = useParam("x", DEFAULT_AXES[kind][0])
  const [yParam, setY] = useParam("y", DEFAULT_AXES[kind][1])
  const [valueParam, setValue] = useParam("value", "pa")
  const season = seasonParam ? Number(seasonParam) : seasons.data?.default
  const minPa = Number(minParam) || 0
  const query = useStatcast(kind, season, minPa)

  const columns = useMemo(
    () =>
      columnsFromMeta<StatRow>(query.data?.columns ?? [], {
        links: { Name: (r) => (num(r.mlbam_id) ? `/research/players/${r.mlbam_id}` : null) },
        sticky: ["Name"],
      }),
    [query.data?.columns],
  )

  const numeric = (query.data?.columns ?? []).filter((c) => normalizeFormat(c.format) !== "str")
  const xCol = numeric.find((c) => c.key === xParam) ?? numeric[0]
  const yCol = numeric.find((c) => c.key === yParam) ?? numeric[1]
  const valueCol = valueParam === "none" ? undefined : numeric.find(c => c.key === valueParam)
  const presets = statcastPresets[kind]
  const activePreset = presets.find(preset => preset.x === xCol?.key && preset.y === yCol?.key && preset.value === valueCol?.key)
  const presetAvailable = (preset: typeof presets[number]) => [preset.x, preset.y, preset.value].every(key => numeric.some(column => column.key === key)) &&
    !!query.data?.rows.some(row => [preset.x, preset.y, preset.value].every(key => num(row[key]) != null))
  function applyPreset(id: string) {
    const preset = presets.find(item => item.id === id)
    if (!preset || !presetAvailable(preset)) return
    const next = new URLSearchParams(params)
    next.set("x", preset.x); next.set("y", preset.y); next.set("value", preset.value)
    setParams(next, { replace: true })
  }
  const teamKey = query.data?.columns.find((c) => c.label === "Team")?.key ?? "team"

  const points = useMemo<ScatterPoint[]>(() => {
    if (!query.data || !xCol || !yCol) return []
    return query.data.rows.flatMap((r) => {
      const x = num(r[xCol.key])
      const y = num(r[yCol.key])
      if (x === null || y === null) return []
      return [
        {
          x,
          y,
          value: valueCol ? num(r[valueCol.key]) : undefined,
          name: String(r.Name ?? ""),
          team: typeof r[teamKey] === "string" ? (r[teamKey] as string) : undefined,
          href: num(r.mlbam_id) ? `/research/players/${r.mlbam_id}` : null,
        },
      ]
    })
  }, [query.data, xCol, yCol, valueCol, teamKey])

  const diagonal =
    !!xCol && !!yCol && xCol.key !== yCol.key && [["est_woba", "woba"], ["est_ba", "ba"], ["est_slg", "slg"], ["xera", "era"]].some(pair => pair.includes(xCol.key) && pair.includes(yCol.key))

  return (
    <>
      <PageHeader
        title="Statcast"
        description="Baseball Savant exit velocity, expected stats, bat tracking and pitch data (2015+)."
      />
      <FilterBar>
        <Field label="Side">
          <Segmented
            value={kind}
            onChange={(k) => {
              const next = new URLSearchParams(params)
              next.set("kind", k)
              for (const key of ["x", "y", "value"]) next.delete(key)
              setParams(next, { replace: true })
            }}
            options={[
              { value: "batting", label: "Batting" },
              { value: "pitching", label: "Pitching" },
            ]}
          />
        </Field>
        <Field label="Season">
          <SeasonSelect value={season} min={seasons.data?.statcast_first} onChange={(s) => setSeason(String(s))} />
        </Field>
        <Field label="Min PA">
          <CommitNumberInput value={minPa} onCommit={(v) => setMin(String(v ?? 0))} ariaLabel="Minimum PA" />
        </Field>
      </FilterBar>

      <Query
        query={query}
        errorTitle="Couldn't load Statcast data"
        loading={
          <div className="space-y-4">
            <Skeleton className="h-[440px] rounded-xl" />
            <Skeleton className="h-96 rounded-xl" />
          </div>
        }
      >
        {(data) =>
          data.rows.length === 0 ? (
            <EmptyState title="No players" description={`No ${kind === "batting" ? "batters" : "pitchers"} with ${minPa}+ PA in ${data.season}.`} />
          ) : (
            <div className="space-y-6">
              {xCol && yCol && (
                <Card className="gap-3 px-4 py-4">
                  <label className="grid gap-1 text-xs font-medium text-muted-foreground">Chart preset
                    <select aria-label="Chart preset" className="h-9 w-full max-w-sm rounded-md border bg-background px-2 text-sm text-foreground" value={activePreset?.id ?? "custom"} onChange={event => applyPreset(event.target.value)}>
                      <option value="custom" disabled>Custom axes / value</option>
                      {presets.map(preset => <option key={preset.id} value={preset.id} disabled={!presetAvailable(preset)}>{preset.label}{presetAvailable(preset) ? "" : " — unavailable this season"}</option>)}
                    </select>
                  </label>
                  {activePreset && <p className="text-xs text-muted-foreground">{activePreset.description}</p>}
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-medium">
                        {yCol.label} vs {xCol.label}
                      </div>
                      <div className="text-xs text-muted-foreground tabular">
                        {points.length} {kind === "batting" ? "batters" : "pitchers"} · {data.season} · click a point
                        to open the player
                        {diagonal && " · dashed line = equal"}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <AxisSelect label="X" columns={numeric} value={xCol.key} onChange={setX} />
                      <AxisSelect label="Y" columns={numeric} value={yCol.key} onChange={setY} />
                      <AxisSelect label="Value" columns={[{ key: "none", label: "Uniform size", format: "str" }, ...numeric]} value={valueCol?.key ?? "none"} onChange={setValue} />
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{valueCol ? `Bubble size: ${valueCol.label ?? valueCol.key}. Larger bubbles mean higher values; missing values use the smallest size and show — on hover.` : "Uniform bubble size."} {data.rows.length - points.length > 0 && `${data.rows.length - points.length} players lack an X or Y measurement and remain in the table.`}</p>
                  <PlayerScatter
                    data={points}
                    xLabel={xCol.label ?? xCol.key}
                    yLabel={yCol.label ?? yCol.key}
                    xFormat={normalizeFormat(xCol.format)}
                    yFormat={normalizeFormat(yCol.format)}
                    valueLabel={valueCol?.label ?? valueCol?.key}
                    valueFormat={valueCol ? normalizeFormat(valueCol.format) : undefined}
                    diagonal={diagonal}
                    onPointClick={(p) => p.href && navigate(p.href)}
                  />
                </Card>
              )}
              <DataTable
                key={kind}
                columns={columns}
                data={data.rows}
                searchPlaceholder="Filter players…"
                getRowId={(r, i) => String(r.mlbam_id ?? i)}
                pageSize={100}
              />
            </div>
          )
        }
      </Query>
    </>
  )
}

function AxisSelect({
  label,
  columns,
  value,
  onChange,
}: {
  label: string
  columns: ApiColumn[]
  value: string
  onChange: (v: string) => void
}) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger size="sm" className="w-32" aria-label={label === "Value" ? "Bubble value" : `${label} axis`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent className="max-h-72">
          {columns.map((c) => (
            <SelectItem key={c.key} value={c.key}>
              {c.label ?? c.key}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
