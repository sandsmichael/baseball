import type { ReactNode } from "react"
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
  type TooltipContentProps,
} from "recharts"
import { formatValue, type ColumnFormat } from "@/components/data/columns"

const AXIS = { fontSize: 11, fill: "var(--muted-foreground)" }

export function ChartTooltipBox({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-md border bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-md">{children}</div>
  )
}

export interface SeriesPoint {
  Season: number
  value: number | null
  Team?: string
}

/** Single-series line of one stat by season. */
export function SeasonLineChart({
  data,
  label,
  format,
  height = 260,
}: {
  data: SeriesPoint[]
  label: string
  format: ColumnFormat
  height?: number
}) {
  const tick = (v: number) => formatValue(v, format === "int" ? "int" : format)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="var(--border)" vertical={false} />
        <XAxis
          dataKey="Season"
          type="number"
          domain={["dataMin", "dataMax"]}
          allowDecimals={false}
          tick={AXIS}
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          minTickGap={16}
          padding={{ left: 8, right: 8 }}
        />
        <YAxis
          tick={AXIS}
          tickLine={false}
          axisLine={false}
          width={48}
          tickFormatter={tick}
          domain={["auto", "auto"]}
        />
        <Tooltip
          cursor={{ stroke: "var(--muted-foreground)", strokeDasharray: "3 3" }}
          content={({ active, payload }: TooltipContentProps) => {
            const p = payload?.[0]?.payload as SeriesPoint | undefined
            if (!active || !p) return null
            return (
              <ChartTooltipBox>
                <div className="font-medium">
                  {p.Season}
                  {p.Team ? <span className="ml-1 font-normal text-muted-foreground">{p.Team}</span> : null}
                </div>
                <div className="tabular">
                  <span className="text-muted-foreground">{label}</span> {formatValue(p.value, format)}
                </div>
              </ChartTooltipBox>
            )
          }}
        />
        <Line
          type="linear"
          dataKey="value"
          stroke="var(--chart-1)"
          strokeWidth={2}
          dot={{ r: 3.5, fill: "var(--chart-1)", stroke: "var(--background)", strokeWidth: 2 }}
          activeDot={{ r: 5, stroke: "var(--background)", strokeWidth: 2 }}
          connectNulls
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}

export interface ScatterPoint {
  x: number
  y: number
  value?: number | null
  name: string
  team?: string
  href?: string | null
}

export function PlayerScatter({
  data,
  xLabel,
  yLabel,
  xFormat,
  yFormat,
  valueLabel,
  valueFormat,
  diagonal,
  onPointClick,
  height = 380,
}: {
  data: ScatterPoint[]
  xLabel: string
  yLabel: string
  xFormat: ColumnFormat
  yFormat: ColumnFormat
  valueLabel?: string
  valueFormat?: ColumnFormat
  /** Draw a y = x reference line (for "expected vs actual" pairs). */
  diagonal?: boolean
  onPointClick?: (p: ScatterPoint) => void
  height?: number
}) {
  const values = data.flatMap(point => point.value != null && Number.isFinite(point.value) ? [point.value] : [])
  const minValue = Math.min(...values), maxValue = Math.max(...values)
  const chartData = valueLabel ? data.map(point => ({ ...point, size: point.value == null || !Number.isFinite(point.value) ? 0 : maxValue > minValue ? (point.value - minValue) / (maxValue - minValue) : .5 })) : data
  const xs = data.map((d) => d.x)
  const ys = data.map((d) => d.y)
  const lo = Math.min(...xs, ...ys)
  const hi = Math.max(...xs, ...ys)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 8, right: 16, bottom: 20, left: 4 }}>
        <CartesianGrid stroke="var(--border)" />
        <XAxis
          type="number"
          dataKey="x"
          name={xLabel}
          domain={["auto", "auto"]}
          tick={AXIS}
          tickLine={false}
          axisLine={{ stroke: "var(--border)" }}
          tickFormatter={(v: number) => formatValue(v, xFormat)}
          label={{ value: xLabel, position: "insideBottom", offset: -12, ...AXIS }}
        />
        <YAxis
          type="number"
          dataKey="y"
          name={yLabel}
          domain={["auto", "auto"]}
          tick={AXIS}
          tickLine={false}
          axisLine={false}
          width={52}
          tickFormatter={(v: number) => formatValue(v, yFormat)}
          label={{ value: yLabel, angle: -90, position: "insideLeft", offset: 10, ...AXIS }}
        />
        {valueLabel && <ZAxis type="number" dataKey="size" domain={[0, 1]} range={[36, 180]} />}
        {diagonal && data.length > 1 && (
          <ReferenceLine
            segment={[
              { x: lo, y: lo },
              { x: hi, y: hi },
            ]}
            stroke="var(--muted-foreground)"
            strokeDasharray="4 4"
            ifOverflow="hidden"
          />
        )}
        <Tooltip
          cursor={{ strokeDasharray: "3 3", stroke: "var(--muted-foreground)" }}
          content={({ active, payload }: TooltipContentProps) => {
            const p = payload?.[0]?.payload as ScatterPoint | undefined
            if (!active || !p) return null
            return (
              <ChartTooltipBox>
                <div className="font-medium">
                  {p.name}
                  {p.team ? <span className="ml-1 font-normal text-muted-foreground">{p.team}</span> : null}
                </div>
                <div className="tabular">
                  <span className="text-muted-foreground">{xLabel}</span> {formatValue(p.x, xFormat)}
                </div>
                <div className="tabular">
                  <span className="text-muted-foreground">{yLabel}</span> {formatValue(p.y, yFormat)}
                </div>
                {valueLabel && <div className="tabular"><span className="text-muted-foreground">{valueLabel}</span> {p.value == null ? "—" : formatValue(p.value, valueFormat ?? "dec1")}</div>}
              </ChartTooltipBox>
            )
          }}
        />
        <Scatter
          data={chartData}
          fill="var(--chart-1)"
          fillOpacity={0.55}
          stroke="var(--background)"
          strokeWidth={1}
          isAnimationActive={false}
          onClick={(p) => onPointClick?.(p.payload as ScatterPoint)}
          className={onPointClick ? "cursor-pointer" : undefined}
        />
      </ScatterChart>
    </ResponsiveContainer>
  )
}
