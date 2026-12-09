import type { CSSProperties } from "react"

// Muted rose and sage keep dense tables calm in both light and dark themes.
const LOW = "190 85 101"
const HIGH = "64 148 112"
const MAX_OPACITY = 0.30
export const heatmapGradient = `linear-gradient(to right, rgb(${LOW} / ${MAX_OPACITY}), transparent 50%, rgb(${HIGH} / ${MAX_OPACITY}))`

export type HeatmapScale = "percentile" | "zscore"

export type HeatmapRange = { low: number; midpoint: number; high: number }

/** Use the full loaded table, so pagination and sorting do not change colors. */
export function heatmapRange(values: unknown[]): HeatmapRange | undefined {
  const sorted = values.filter((v): v is number => typeof v === "number" && Number.isFinite(v)).sort((a, b) => a - b)
  if (!sorted.length) return undefined
  const middle = Math.floor(sorted.length / 2)
  return { low: sorted[0], midpoint: sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2, high: sorted[sorted.length - 1] }
}

/** Adaptive table ranges or fixed population scales for other views. */
export function heatmapStyle(value: unknown, scale?: HeatmapScale, range?: HeatmapRange): CSSProperties | undefined {
  if (!scale || typeof value !== "number" || !Number.isFinite(value)) return undefined
  const distance = range
    ? (value - range.midpoint) / ((value < range.midpoint ? range.midpoint - range.low : range.high - range.midpoint) || 1)
    : scale === "percentile" ? (value - 50) / 50 : value / 3
  const intensity = Math.min(1, Math.abs(distance))
  if (intensity < 0.001) return undefined
  return { backgroundColor: `rgb(${distance < 0 ? LOW : HIGH} / ${MAX_OPACITY * Math.pow(intensity, 0.85)})` }
}
