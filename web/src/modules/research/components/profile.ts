import type { ApiColumn } from "@/components/data/columns"
import type { CareerTotals, StatRow, StatTable } from "../api"
import { num } from "../lib"

export type ColumnGroup = "standard" | "advanced" | "custom" | "all"

const GROUP_LABELS: Record<ColumnGroup, string> = {
  standard: "Standard",
  advanced: "Advanced",
  custom: "Custom",
  all: "All",
}

export const columnGroups = (kind: "bat" | "pit") =>
  (Object.keys(kind === "bat" ? BAT_GROUPS : PIT_GROUPS) as ColumnGroup[])
    .concat("all")
    .map((value) => ({ value, label: GROUP_LABELS[value] }))

const BAT_GROUPS: Partial<Record<ColumnGroup, string[]>> = {
  standard: ["Season", "Team", "Age", "G", "PA", "HR", "R", "RBI", "SB", "AVG", "OBP", "SLG", "OPS", "WAR"],
  advanced: ["Season", "Team", "PA", "BB%", "K%", "ISO", "BABIP", "wOBA", "wRC+", "Offense", "Defense", "WAR"],
  custom: ["Season", "Team", "PA", "AVG", "OBP", "SLG", "wOBA", "xwOBA", "Bat Speed", "Barrel%", "HardHit%", "wRC+", "Offense", "Defense", "WAR"],
}

const PIT_GROUPS: Partial<Record<ColumnGroup, string[]>> = {
  standard: ["Season", "Team", "Age", "W", "L", "SV", "G", "GS", "IP", "ERA", "WAR"],
  advanced: ["Season", "Team", "IP", "K/9", "BB/9", "HR/9", "BABIP", "LOB%", "GB%", "ERA", "FIP", "xFIP", "WAR"],
}

export function pickColumns(columns: ApiColumn[], kind: "bat" | "pit", group: ColumnGroup): ApiColumn[] {
  const keys = (kind === "bat" ? BAT_GROUPS : PIT_GROUPS)[group]
  if (!keys) return columns
  return keys.map((k) => columns.find((c) => c.key === k)).filter((c): c is ApiColumn => !!c)
}

/** Add derived OPS (OBP + SLG) to a batting table when the API doesn't send it. */
export function withOps(table: StatTable): StatTable {
  const keys = table.columns.map((c) => c.key)
  if (keys.includes("OPS") || !keys.includes("OBP") || !keys.includes("SLG")) return table
  const at = keys.indexOf("SLG") + 1
  const columns = [...table.columns.slice(0, at), { key: "OPS", label: "OPS", format: "rate" }, ...table.columns.slice(at)]
  const rows = table.rows.map((r) => {
    const obp = num(r.OBP)
    const slg = num(r.SLG)
    return { ...r, OPS: obp !== null && slg !== null ? obp + slg : null }
  })
  return { ...table, columns, rows }
}

/** Savant columns joined onto FanGraphs batting seasons (one combined row per season). */
const STATCAST_JOIN: [string, string][] = [
  ["est_woba", "xwOBA"],
  ["avg_bat_speed", "Bat Speed"],
  ["brl_percent", "Barrel%"],
  ["ev95percent", "HardHit%"],
]

export function withStatcast(table: StatTable, statcast: StatTable): StatTable {
  const joins = STATCAST_JOIN.flatMap(([src, key]) => {
    const col = statcast.columns.find((c) => c.key === src)
    return col ? [{ src, col: { ...col, key, label: key } }] : []
  })
  if (!joins.length || !statcast.rows.length) return table
  const bySeason = new Map(statcast.rows.map((r) => [Number(r.Season), r]))
  const rows = table.rows.map((r) => {
    const sc = bySeason.get(Number(r.Season))
    return { ...r, ...Object.fromEntries(joins.map(({ src, col }) => [col.key, sc?.[src] ?? null])) }
  })
  return { ...table, columns: [...table.columns, ...joins.map((j) => j.col)], rows }
}

const div = (a: number | null | undefined, b: number | null | undefined, k = 1) =>
  a != null && b ? (a / b) * k : null

/** Total IP from FanGraphs notation season values (.1 / .2 are thirds), back to notation. */
export function sumIp(rows: StatRow[]): number | null {
  let outs = 0
  let any = false
  for (const r of rows) {
    const ip = num(r.IP)
    if (ip === null) continue
    any = true
    outs += Math.floor(ip) * 3 + Math.round((ip % 1) * 10)
  }
  return any ? Math.floor(outs / 3) + (outs % 3) / 10 : null
}

/** Notation IP (208.2) → true innings (208.667). */
export const trueInnings = (ip: number | null) => (ip === null ? null : Math.floor(ip) + ((ip % 1) * 10) / 3)

export function battingTotals(c: CareerTotals): StatRow {
  const avg = div(c.H, c.AB)
  const obp = c.H != null && c.BB != null && c.HBP != null && c.AB != null && c.SF != null
    ? div(c.H + c.BB + c.HBP, c.AB + c.BB + c.HBP + c.SF) : null
  const slg = c.H != null && c["2B"] != null && c["3B"] != null && c.HR != null
    ? div(c.H + c["2B"] + 2 * c["3B"] + 3 * c.HR, c.AB) : null
  return {
    Season: "Career",
    Team: `${c.seasons ?? "?"} yrs`,
    G: c.G,
    PA: c.PA,
    AB: c.AB,
    H: c.H,
    HR: c.HR,
    R: c.R,
    RBI: c.RBI,
    SB: c.SB,
    BB: c.BB,
    SO: c.SO,
    AVG: avg,
    OBP: obp, SLG: slg, OPS: obp !== null && slg !== null ? obp + slg : null,
    Offense: c.Offense, Defense: c.Defense,
    "BB%": div(c.BB, c.PA),
    "K%": div(c.SO, c.PA),
    WAR: c.WAR,
  }
}

export function pitchingTotals(c: CareerTotals, rows: StatRow[]): StatRow {
  const ip = sumIp(rows) ?? c.IP ?? null
  const inn = trueInnings(ip)
  return {
    Season: "Career",
    Team: `${c.seasons ?? "?"} yrs`,
    W: c.W,
    L: c.L,
    SV: c.SV,
    G: c.G,
    GS: c.GS,
    IP: ip,
    ERA: div(c.ER, inn, 9),
    WHIP: c.H != null && c.BB != null ? div(c.H + c.BB, inn) : null,
    SO: c.SO,
    "K/9": div(c.SO, inn, 9),
    "BB/9": div(c.BB, inn, 9),
    WAR: c.WAR,
  }
}

/** Numeric, chartable columns of a season table. */
export const chartableColumns = (columns: ApiColumn[]) =>
  columns.filter((c) => c.format && c.format !== "str" && c.key !== "Season" && c.key !== "Age")
