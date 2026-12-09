import type { PlayerProfile, StatRow } from "../api"
import { battingTotals, pitchingTotals } from "./profile"
import { num } from "../lib"
import type { ColumnFormat } from "@/components/data/columns"

export type ComparisonMode = "season" | "career" | "projections"
export type ComparisonKind = "bat" | "pit"
export type ComparisonMetric = { key: string; label?: string; format: ColumnFormat; direction?: "high" | "low" }
const metric = (key: string, format: ColumnFormat = "int", direction?: "high" | "low", label?: string): ComparisonMetric => ({ key, format, direction, label })

// Extend comparisons by adding metric groups here; rendering and leader/delta calculations are shared.
export const COMPARISON_GROUPS: Record<ComparisonKind, { title: string; metrics: ComparisonMetric[] }[]> = {
  bat: [
    { title: "Production", metrics: [metric("WAR", "dec1", "high"), metric("G"), metric("PA"), metric("HR", "int", "high"), metric("R", "int", "high"), metric("RBI", "int", "high"), metric("SB", "int", "high")] },
    { title: "Hitting & discipline", metrics: [metric("AVG", "rate", "high"), metric("OBP", "rate", "high"), metric("SLG", "rate", "high"), metric("OPS", "rate", "high"), metric("wRC+", "dec1", "high"), metric("wOBA", "rate", "high"), metric("BB%", "pct", "high"), metric("K%", "pct", "low"), metric("ISO", "rate", "high"), metric("BABIP", "rate")] },
    { title: "WAR components · runs", metrics: [metric("Offense", "dec1", "high", "Offense"), metric("Defense", "dec1", "high", "Defense"), metric("Batting", "dec1", "high"), metric("BaseRunning", "dec1", "high", "Baserunning"), metric("Fielding", "dec1", "high"), metric("Positional", "dec1", undefined, "Position adjustment"), metric("Replacement", "dec1"), metric("wLeague", "dec1", undefined, "League adjustment"), metric("RAR", "dec1", "high")] },
  ],
  pit: [
    { title: "Workload & results", metrics: [metric("WAR", "dec1", "high"), metric("G"), metric("GS"), metric("IP", "dec1"), metric("W", "int", "high"), metric("L", "int", "low"), metric("SV", "int", "high")] },
    { title: "Run prevention & command", metrics: [metric("ERA", "dec2", "low"), metric("FIP", "dec2", "low"), metric("xFIP", "dec2", "low"), metric("WHIP", "dec2", "low"), metric("SO", "int", "high"), metric("K/9", "dec2", "high"), metric("BB/9", "dec2", "low"), metric("HR/9", "dec2", "low"), metric("K%", "pct", "high"), metric("BB%", "pct", "low"), metric("GB%", "pct")] },
  ],
}

export function comparisonRow(profile: PlayerProfile, kind: ComparisonKind, mode: ComparisonMode, season: number): StatRow | undefined {
  if (mode === "projections") return profile.projections[kind].rows[0]
  const table = kind === "bat" ? profile.batting : profile.pitching
  if (mode === "career") {
    const totals = kind === "bat" ? profile.career.batting : profile.career.pitching
    if (!totals || !table.rows.length) return undefined
    return { ...totals, ...(kind === "bat" ? battingTotals(totals) : pitchingTotals(totals, table.rows)) }
  }
  const row = table.rows.find((r) => num(r.Season) === season)
  if (!row || kind === "pit" || num(row.OPS) !== null) return row
  const obp = num(row.OBP), slg = num(row.SLG)
  return { ...row, OPS: obp !== null && slg !== null ? obp + slg : null }
}

export function metricLeader(rows: (StatRow | undefined)[], metric: ComparisonMetric): number | null {
  if (!metric.direction) return null
  const values = rows.map((row) => num(row?.[metric.key])).filter((value): value is number => value !== null)
  if (values.length < 2 || new Set(values).size === 1) return null
  return metric.direction === "high" ? Math.max(...values) : Math.min(...values)
}
