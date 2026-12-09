import type { RosterPlayer } from "./api"

/** Fantasy helpers: roster slots, player status, score parsing. */

export const BATTER_SLOTS = ["C", "1B", "2B", "3B", "SS", "CI", "MI", "IF", "LF", "CF", "RF", "OF", "Util"]
export const PITCHER_SLOTS = ["SP", "RP", "P"]
export const IL_SLOTS = ["IL", "IL+", "IL10", "IL60", "DL", "NA"]
const SLOT_ORDER = [...BATTER_SLOTS, ...PITCHER_SLOTS, "BN", ...IL_SLOTS]

/** "OF_2" → "OF". */
export const baseSlot = (slot: string) => slot.replace(/_\d+$/, "")

export const isActiveSlot = (slot: string) => {
  const s = baseSlot(slot)
  return BATTER_SLOTS.includes(s) || PITCHER_SLOTS.includes(s)
}
export const isBench = (slot: string) => baseSlot(slot) === "BN"
export const isILSlot = (slot: string) => IL_SLOTS.includes(baseSlot(slot))

/** Sort key for a slot label (with optional _N suffix). */
export function slotRank(slot: string): number {
  const i = SLOT_ORDER.indexOf(baseSlot(slot))
  const n = Number(slot.split("_")[1] ?? 0)
  return (i === -1 ? 90 : i) * 100 + n
}

export const sortBySlot = <T extends { slot: string }>(rows: T[]) =>
  [...rows].sort((a, b) => slotRank(a.slot) - slotRank(b.slot))

export const positionsOf = (positions: string) =>
  positions
    .split(",")
    .map((p) => p.trim())
    .filter(Boolean)

export const isPitcherPositions = (positions: string) =>
  positionsOf(positions).some((p) => PITCHER_SLOTS.includes(p))

/** Slots a player can be moved to, based on his eligible positions. */
export function eligibleSlots(positions: string): string[] {
  const pos = positionsOf(positions)
  const out = new Set<string>()
  for (const p of pos) {
    if (["LF", "CF", "RF"].includes(p)) out.add("OF")
    if (p !== "Util" && p !== "P") out.add(p)
  }
  if (pos.some((p) => BATTER_SLOTS.includes(p))) out.add("Util")
  if (pos.some((p) => PITCHER_SLOTS.includes(p))) out.add("P")
  return [...out].sort((a, b) => slotRank(a) - slotRank(b))
}

/** Real-life injury statuses that make a player IL-eligible. */
const IL_STATUSES = ["IL", "IL7", "IL10", "IL15", "IL60", "DL", "DL10", "DL15", "DL60"]
export const isInjured = (status: string | undefined) => !!status && IL_STATUSES.includes(status.toUpperCase())

export type Tone = "good" | "bad" | "warn" | "info" | "muted" | "neutral" | "accent"

export function statusTone(status: string): Tone {
  const s = status.toUpperCase()
  if (isInjured(s)) return "bad"
  if (s === "DTD" || s === "SUSP" || s === "O") return "warn"
  if (s === "NA") return "muted"
  return "neutral"
}

export function slotTone(slot: string): Tone {
  const s = baseSlot(slot)
  if (BATTER_SLOTS.includes(s)) return "info"
  if (PITCHER_SLOTS.includes(s)) return "good"
  if (s === "BN") return "muted"
  if (s === "NA") return "warn"
  if (IL_SLOTS.includes(s)) return "bad"
  return "neutral"
}

export const TONE_CLASS: Record<Tone, string> = {
  good: "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  bad: "bg-red-500/12 text-red-700 dark:text-red-300",
  warn: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  info: "bg-sky-500/12 text-sky-800 dark:text-sky-300",
  accent: "bg-violet-500/12 text-violet-700 dark:text-violet-300",
  muted: "bg-muted text-muted-foreground",
  neutral: "bg-secondary text-secondary-foreground",
}

export const WIN_TEXT = "text-emerald-700 dark:text-emerald-400"
export const LOSE_TEXT = "text-red-600 dark:text-red-400"

/** Parse a Yahoo score string ("7", "103.40") to a number, or null. */
export function num(v: unknown): number | null {
  if (v === null || v === undefined || v === "") return null
  const n = typeof v === "number" ? v : Number.parseFloat(String(v))
  return Number.isFinite(n) ? n : null
}

export type Outcome = "win" | "loss" | "tie" | null
export function outcome(mine: unknown, theirs: unknown): Outcome {
  const a = num(mine)
  const b = num(theirs)
  if (a === null || b === null) return null
  return a > b ? "win" : a < b ? "loss" : "tie"
}

/** "Yahoo Prize League 1234" → "Prize League 1234". */
export const shortLeague = (name: string) => name.replace(/^Yahoo\s+/i, "").trim()

/** Human age: 42 → "42s", 300 → "5m", 7200 → "2h". */
export function fmtAge(seconds: number): string {
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))}s`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`
  return `${Math.round(seconds / 3600)}h`
}

export const SCORING_LABEL: Record<string, string> = {
  categories: "H2H categories",
  points: "H2H points",
  roto: "Rotisserie",
}

/** Display order for scoring methods. */
export const SCORING_ORDER = ["categories", "roto", "points"]

// ── Stat formatting for ad-hoc stat dicts (Yahoo + FanGraphs keys) ────────────

const RATE_STATS = new Set(["AVG", "OBP", "SLG", "OPS", "BABIP", "ISO", "wOBA", "xwOBA", "xBA", "xSLG"])
const DEC2_STATS = new Set(["ERA", "WHIP", "FIP", "xFIP", "xERA", "SIERA", "K/9", "BB/9", "HR/9", "K/BB"])
const DEC1_STATS = new Set(["IP", "WAR", "EV"])
const PCT_STATS = new Set(["BB%", "K%", "Barrel%", "HardHit%", "K-BB%", "LOB%", "GB%"])

/** Format a stat by its column name: AVG → ".285", ERA → "3.45", BB% → "11.1%", counts rounded. */
export function fmtStat(key: string, v: unknown): string {
  const n = num(v)
  if (n === null) return v === null || v === undefined || v === "" ? "—" : String(v)
  const k = key.replace(/^proj_/, "")
  if (RATE_STATS.has(k)) return n.toFixed(3).replace(/^(-?)0\./, "$1.")
  if (DEC2_STATS.has(k)) return n.toFixed(2)
  if (DEC1_STATS.has(k)) return n.toFixed(1)
  if (PCT_STATS.has(k)) return `${(Math.abs(n) <= 1 ? n * 100 : n).toFixed(1)}%`
  return Math.round(n).toLocaleString("en-US")
}

/** Stats where lower is better (for coloring). */
export const LOWER_IS_BETTER = new Set(["ERA", "WHIP", "FIP", "xERA", "BB/9", "HR/9", "L", "BB"])

// ── Roster grouping ───────────────────────────────────────────────────────────

export interface RosterSection {
  title: string
  rows: RosterPlayer[]
}

/** Batters / pitchers / bench / injured groups, each sorted by slot. */
export function rosterSections(players: RosterPlayer[]): RosterSection[] {
  const active = sortBySlot(players.filter((p) => isActiveSlot(p.slot)))
  const pitcherSlot = (p: RosterPlayer) => PITCHER_SLOTS.includes(baseSlot(p.slot))
  return [
    { title: "Batters", rows: active.filter((p) => !pitcherSlot(p)) },
    { title: "Pitchers", rows: active.filter(pitcherSlot) },
    {
      title: "Bench",
      rows: players.filter((p) => isBench(p.slot)).sort((a, b) => Number(isPitcherPositions(a.positions)) - Number(isPitcherPositions(b.positions))),
    },
    { title: "Injured / NA", rows: sortBySlot(players.filter((p) => isILSlot(p.slot))) },
    { title: "Other", rows: players.filter((p) => !isActiveSlot(p.slot) && !isBench(p.slot) && !isILSlot(p.slot)) },
  ].filter((s) => s.rows.length > 0)
}
