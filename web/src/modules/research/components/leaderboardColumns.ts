import type { ApiColumn } from "@/components/data/columns"

/** Display format changes values, never the stat's name. */
export function leaderboardColumns(columns: ApiColumn[]): ApiColumn[] {
  return columns.map(column => {
    const total = /^(h2h|roto|points)_(zscore|value|z_rank|rank)$/.exec(column.key)
    const component = /^(points_)?(?:z_|percentile_)(.+)$/.exec(column.key)
    const label = total
      ? `${{ h2h: "H2H", roto: "Roto", points: "Points" }[total[1]]} ${total[2].endsWith("rank") ? "rank" : "value"}`
      : component
        ? `${component[1] ? "Points " : ""}${component[2].replaceAll("_", " ")}`
        : (column.label ?? column.key).replace(/\s+(?:%ile|percentile|z-score|zscore|z)$/i, "")
    return { ...column, label }
  })
}
