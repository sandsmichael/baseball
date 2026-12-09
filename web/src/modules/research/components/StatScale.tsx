import { heatmapGradient } from "@/components/data/heatmap"
import { useParam } from "../lib"
import { Field, Segmented } from "./controls"

export function useStatScale() {
  const [value, setValue] = useParam("scale", "raw")
  return [value === "percentile" || value === "zscore" ? value : "raw", setValue] as const
}

export function StatScale({ profile = false, adaptive = false }: { profile?: boolean; adaptive?: boolean }) {
  const [scale, setScale] = useStatScale()
  return <div className="my-3 space-y-2">
    <Field label="Stat display">
      <Segmented value={scale} onChange={setScale} options={[
        { value: "raw", label: "Raw stats" },
        { value: "percentile", label: "Percentile ranks" },
        { value: "zscore", label: "Z-scores" },
      ]} />
    </Field>
    {scale !== "raw" && <div className="flex max-w-sm items-center gap-2 text-xs text-muted-foreground" aria-label="Heatmap: red is lower, neutral is midpoint, green is higher">
      <span>{adaptive ? "Min" : scale === "percentile" ? "0" : "−3σ"} · Lower</span>
      <span className="h-2.5 flex-1 rounded-full ring-1 ring-border/40" style={{ background: heatmapGradient }} />
      <span>{adaptive ? "Max" : scale === "percentile" ? "100" : "+3σ"} · Higher</span>
    </div>}
    {scale !== "raw" && <p className="text-xs text-muted-foreground">
      {profile ? "Each season compares against that year's qualified hitters (3.1 PA/team game) or pitchers (1 IP/team game). " : "Season stats use all players meeting the PA/IP minimum, before search or pagination. "}
      Projections use the selected provider’s top 500 by WAR (PA/IP fallback).
      Percentiles run 0–100 with ties sharing their midpoint; z-scores use population standard deviation (0 = average).
      Higher means a higher stat, not necessarily better (e.g. ERA). Missing comparisons show a dash. Age stays raw.
      {adaptive && " Heatmaps center on each score column’s median across the loaded table; ranks are uncolored."}
      {profile && " Career totals are available in Raw stats."}
    </p>}
  </div>
}
