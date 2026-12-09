import { useSearchParams } from "react-router"

export { useDebounced } from "@/lib/hooks"

/** Read/write a single URL search param (replace history so back works per page, not per click). */
export function useParam(key: string, fallback: string): [string, (v: string | null) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(key) ?? fallback
  const set = (v: string | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (v === null || v === "" || v === fallback) next.delete(key)
        else next.set(key, v)
        return next
      },
      { replace: true },
    )
  return [value, set]
}

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null)
export { num }

/** Profile link for a table row: FanGraphs IDfg first, MLBAM id as fallback (the API accepts both). */
export function playerHref(row: Record<string, unknown>): string | null {
  const id = num(row.IDfg) ?? num(row.mlbam_id)
  return id ? `/research/players/${id}` : null
}

export function seasonList(first: number, last: number): number[] {
  return Array.from({ length: last - first + 1 }, (_, i) => last - i)
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ["KB", "MB", "GB", "TB"]
  let v = bytes / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(v >= 100 ? 0 : 1)} ${units[i]}`
}

export function fmtRelative(iso: string | null | undefined): string {
  if (!iso) return "—"
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return "just now"
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—"
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  return d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" })
}

export function ageFrom(birth: string | null | undefined, until?: string | null): number | null {
  if (!birth) return null
  const b = new Date(`${birth}T00:00:00`)
  const e = until ? new Date(`${until}T00:00:00`) : new Date()
  let age = e.getFullYear() - b.getFullYear()
  if (e.getMonth() < b.getMonth() || (e.getMonth() === b.getMonth() && e.getDate() < b.getDate())) age--
  return age
}

export const searchResultHref = (p: { id: number | null; mlbam_id: number | null }) =>
  `/research/players/${p.id ?? p.mlbam_id}`
