export { cn } from "cn"

type Num = number | null | undefined

const isMissing = (v: Num): v is null | undefined =>
  v === null || v === undefined || Number.isNaN(v)

export const DASH = "—"

/** Fixed-decimal number with thousands separators: fmtNum(1234.5, 1) → "1,234.5". */
export function fmtNum(v: Num, digits = 0): string {
  if (isMissing(v)) return DASH
  return v.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

/** Integer with thousands separators: fmtInt(12345) → "12,345". */
export const fmtInt = (v: Num) => fmtNum(v, 0)

/** Baseball rate stat without leading zero: fmtRate(0.3125) → ".313", fmtRate(1.05) → "1.050". */
export function fmtRate(v: Num, digits = 3): string {
  if (isMissing(v)) return DASH
  const s = v.toFixed(digits)
  return s.replace(/^(-?)0\./, "$1.")
}

/**
 * Percentage. By default `v` is a fraction (0.123 → "12.3%");
 * pass `{ fraction: false }` when the value is already in percent units (12.3 → "12.3%").
 */
export function fmtPct(v: Num, digits = 1, { fraction = true } = {}): string {
  if (isMissing(v)) return DASH
  return `${(fraction ? v * 100 : v).toFixed(digits)}%`
}

/** Signed number, e.g. for deltas: fmtSigned(2.5, 1) → "+2.5". */
export function fmtSigned(v: Num, digits = 0): string {
  if (isMissing(v)) return DASH
  const s = fmtNum(Math.abs(v), digits)
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s
}
