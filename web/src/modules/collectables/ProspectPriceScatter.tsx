import { PlayerProfileLink, playerProfileHref } from "./PlayerProfileLink"
import { money as dollars } from "./priceFormatting"
import { useGradeSource } from "../research/components/GradeSource"
import { useState } from "react"
import { CartesianGrid, Legend, Scatter, ScatterChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { EmptyState } from "@/components/data/EmptyState"
import { Field, FilterBar, Segmented } from "../research/components/controls"
import { priceGrades } from "./prospectPricing"
import { ScatterPlayerLabels } from "./ScatterPlayerLabels"
import { ProspectPriceHistory } from "./ProspectPriceHistory"
import { queryPricePoints, type PricePoint, type ScatterResult } from "./queryScatterData"
import type { ProspectQuery } from "./ProspectQueries"

type Point = PricePoint & { x: number; pointId: string }
const grades = Array.from({ length: 13 }, (_, i) => String(20 + i * 5)).flatMap(grade => grade === "80" ? [grade] : [grade, `${grade}+`])

export default function ProspectPriceScatter({ results, queryId, grade, hours, season }: {
  results: ScatterResult[]; queryId: ProspectQuery; grade: string; hours: number; season: number
}) {
  const [gradeSource] = useGradeSource()
  const provider = gradeSource === "pipeline" ? "MLB Pipeline" : "FanGraphs"
  const gradeLabel = gradeSource === "pipeline" ? "Overall grade" : "FV"
  const cosmic = queryId === "cosmic-war100"
  const [metric, setMetric] = useState("rank")
  const [selected, setSelected] = useState<string | null>(null)
  const priced = queryPricePoints(results, cosmic, grade)
  const points: Point[] = priced.flatMap(player => {
    const x = metric === "fv" ? grades.indexOf(String(player.FV)) : metric === "war" ? player.WAR : player.overall_rank
    return x != null && Number.isFinite(x) && (metric === "war" || x >= (metric === "fv" ? 0 : 1))
      ? [{ ...player, x, pointId: `${player.prospect_id}:${player.bucket}` }] : []
  })
  const buckets = [...new Set(points.map(point => point.bucket))]
  const bucketLabel = (bucket: string) => cosmic ? `/${bucket}` : priceGrades.find(grade => grade.value === bucket)?.label ?? "Other / uncertain grade"
  const xLabel = metric === "fv" ? `${provider} ${gradeSource === "pipeline" ? "overall grade" : "future value (FV)"}` : metric === "war" ? "WAR" : cosmic ? "WAR leaderboard rank" : `${provider} overall rank`
  const selectedPlayer = points.find(point => point.pointId === selected)
  return <>
    <FilterBar className="mb-0 shrink-0">
      <Field label="Compare price with"><Segmented value={metric} onChange={setMetric} options={[
        { value: "rank", label: cosmic ? "WAR rank" : "Prospect rank" },
        cosmic ? { value: "war", label: "WAR" } : { value: "fv", label: gradeSource === "pipeline" ? "Overall grade" : "Future value (FV)" },
      ]} /></Field>
    </FilterBar>
    {points.length ? <>
      <div className="flex min-h-80 min-w-0 flex-1 flex-col rounded-xl border bg-card p-2" role="region" aria-label="Query results price scatter plot" title="Median listing price in USD; hover for details or select a player. Missing prices are omitted.">
        <div className="min-h-0 flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 24, right: 30, bottom: 28, left: 4 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis type="number" dataKey="x" name={xLabel} domain={['dataMin', 'dataMax']}
              ticks={metric === "fv" ? [...new Set(points.map(p => p.x))].sort((a, b) => a - b) : undefined}
              tickFormatter={value => metric === "fv" ? grades[value] ?? "" : String(value)} label={{ value: xLabel, position: "insideBottom", offset: -18 }} tick={{ fontSize: 12 }} />
            <YAxis type="number" dataKey="y" name="Median price" domain={[0, 'auto']} tickFormatter={value => dollars(Number(value))} width={70} tick={{ fontSize: 12 }} />
            <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ active, payload }) => {
              const point = payload?.[0]?.payload as Point | undefined
              if (!active || !point) return null
              return <div className="max-w-72 rounded-lg border bg-popover p-3 text-sm shadow-md">
                <p className="font-semibold">{point.Name} · {point.Pos ?? '—'}</p>
                <p>{point.Team} · {cosmic ? `WAR ${point.WAR ?? '—'}` : `${gradeLabel} ${point.FV ?? '—'}`} · Rank {point.overall_rank ?? '—'}</p>
                <p>{bucketLabel(point.bucket)} median: {dollars(point.y)} · {point.count} listings</p>
                <p className="text-xs text-muted-foreground">Saved {new Date(point.fetchedAt).toLocaleString()}</p>
                {point.truncated && <p className="text-xs">Search result limit reached</p>}
              </div>
            }} />
            <Legend verticalAlign="top" />
            {buckets.map((bucket, index) => <Scatter key={bucket} name={bucketLabel(bucket)} data={points.filter(point => point.bucket === bucket)}
              fill={`var(--chart-${index % 5 + 1})`} fillOpacity={0.7} isAnimationActive={false} className="cursor-pointer"
              onClick={point => setSelected((point.payload as Point).pointId)} />)}
            <ScatterPlayerLabels points={points.map(point => ({ ...point, prospect_id: point.pointId }))} selected={selected} />
          </ScatterChart>
        </ResponsiveContainer>
        </div>
      </div>
      {selectedPlayer && <div className="flex shrink-0 flex-wrap items-center gap-3 rounded-lg border p-2 text-sm">
        <PlayerProfileLink href={playerProfileHref(selectedPlayer.prospect_id, !cosmic, season)} name={selectedPlayer.Name} />
        <span>{bucketLabel(selectedPlayer.bucket)} · {dollars(selectedPlayer.y)} median · {selectedPlayer.count} listings</span>
        <ProspectPriceHistory id={selectedPlayer.prospect_id} name={selectedPlayer.Name} queryId={queryId} hours={hours} />
      </div>}
      <details className="shrink-0 rounded-lg border p-2 text-sm">
        <summary className="cursor-pointer">View plotted results ({points.length})</summary>
        <div className="mt-3 max-h-80 overflow-auto"><table className="w-full text-left text-sm">
          <thead><tr className="border-b"><th className="p-2">Player</th><th className="p-2">Rank</th><th className="p-2">{cosmic ? "WAR" : gradeLabel}</th><th className="p-2">{cosmic ? "Serial" : "Grade"}</th><th className="p-2">Median</th></tr></thead>
          <tbody>{points.map(point => <tr key={point.pointId} className="border-b last:border-0"><td className="p-2"><PlayerProfileLink href={playerProfileHref(point.prospect_id, !cosmic, season)} name={point.Name} /></td><td className="p-2">{point.overall_rank ?? "Unranked"}</td><td className="p-2">{(cosmic ? point.WAR : point.FV) ?? '—'}</td><td className="p-2">{bucketLabel(point.bucket)}</td><td className="p-2">{dollars(point.y)}</td></tr>)}</tbody>
        </table></div>
      </details>
    </> : <EmptyState title="No matching prices to plot" description={cosmic ? "No saved medians match these players. Adjust the player filters or run a scan to collect prices." : "No saved medians match this view. Adjust the player or grade filters, select FV to include unranked prospects, or run a scan to collect prices."} />}
  </>
}
