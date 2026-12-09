import { usePlotArea, useXAxisScale, useYAxisScale } from "recharts"

type Point = { prospect_id: string; Name: string; x: number; y: number; overall_rank: number | null }
type Box = { x: number; y: number; width: number; height: number }
const overlaps = (a: Box, b: Box) => a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y

function lastName(name: string) {
  const parts = name.trim().split(/\s+/)
  // Retain surname particles and suffixes, e.g. De La Cruz and Guerrero Jr.
  let start = parts.length - 1
  if (/^(jr\.?|sr\.?|ii|iii|iv)$/i.test(parts[start]) && start > 0) start--
  while (start > 0 && /^(de|del|la|las|los|van|von|da|dos)$/i.test(parts[start - 1])) start--
  return parts.slice(start).join(" ")
}

/** Lay out labels in chart pixels so collisions are re-evaluated on every resize. */
export function ScatterPlayerLabels({ points, selected }: { points: Point[]; selected: string | null }) {
  const area = usePlotArea()
  const xScale = useXAxisScale()
  const yScale = useYAxisScale()
  if (!area || !xScale || !yScale) return null
  const positioned = points.map(point => ({ ...point, px: xScale(point.x), py: yScale(point.y) }))
    .filter((p): p is Point & { px: number; py: number } => typeof p.px === "number" && typeof p.py === "number" && Number.isFinite(p.px) && Number.isFinite(p.py))
    .sort((a, b) => Number(b.prospect_id === selected) - Number(a.prospect_id === selected) || (a.overall_rank ?? Infinity) - (b.overall_rank ?? Infinity))
  const dots: Box[] = positioned.map(p => ({ x: p.px - 7, y: p.py - 7, width: 14, height: 14 }))
  const occupied: Box[] = []
  const labels = positioned.flatMap(point => {
    const name = lastName(point.Name)
    // Conservative text-width estimate for 11px Geist; padding keeps names apart.
    const width = [...name].reduce((w, c) => w + (/[MWmw]/.test(c) ? 10 : /[ilIjtfr .']/u.test(c) ? 4 : 7), 0) + 4
    const height = 16
    const offsets = [[10, -8], [-width - 10, -8], [10, -24], [-width - 10, -24], [10, 8], [-width - 10, 8], [-width / 2, -26], [-width / 2, 10]]
    for (const [dx, dy] of offsets) {
      const box = { x: point.px + dx, y: point.py + dy, width, height }
      if (box.x < area.x || box.x + width > area.x + area.width || box.y < area.y || box.y + height > area.y + area.height) continue
      if (dots.some(dot => overlaps(box, dot)) || occupied.some(other => overlaps(box, other))) continue
      occupied.push(box)
      return [<text key={point.prospect_id} x={box.x + 2} y={box.y + 11}
        fontSize={11} fontWeight={point.prospect_id === selected ? 600 : 450}
        fill={point.prospect_id === selected ? "var(--foreground)" : "var(--muted-foreground)"}
        stroke="var(--card)" strokeWidth={3} paintOrder="stroke" strokeLinejoin="round"
      >{name}</text>]
    }
    return []
  })
  return <g pointerEvents="none" aria-hidden="true" className="scatter-player-labels">{labels}</g>
}
