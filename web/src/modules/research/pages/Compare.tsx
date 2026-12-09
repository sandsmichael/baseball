import { ArrowLeftRight, X } from "lucide-react"
import { Fragment, useState } from "react"
import { Link } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { EmptyState } from "@/components/data/EmptyState"
import { StatLabel } from "@/components/data/StatLabel"
import { formatValue } from "@/components/data/columns"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import { useComparisonPlayers, useProjectionSystems, useSeasons, type PlayerSearchResult } from "../api"
import { PlayerSearchBox } from "../components/PlayerSearchBox"
import { Field, FilterBar, SeasonSelect, Segmented } from "../components/controls"
import { COMPARISON_GROUPS, comparisonRow, metricLeader, type ComparisonKind, type ComparisonMode } from "../components/comparison"
import { num, useParam } from "../lib"

export default function ComparePlayers() {
  const [playersParam, setPlayers] = useParam("players", "")
  const ids = [...new Set(playersParam.split(",").map(Number).filter((id) => Number.isSafeInteger(id) && id > 0))].slice(0, 5)
  const [names, setNames] = useState<Record<number, string>>({})
  const [modeParam, setMode] = useParam("mode", "season")
  const mode: ComparisonMode = modeParam === "career" || modeParam === "projections" ? modeParam : "season"
  const [kindParam, setKind] = useParam("kind", "bat")
  const kind: ComparisonKind = kindParam === "pit" ? "pit" : "bat"
  const [seasonParam, setSeason] = useParam("season", "")
  const [system, setSystem] = useParam("system", "steamer")
  const [referenceParam, setReference] = useParam("reference", "")
  const [currentYear] = useState(() => new Date().getFullYear())
  const seasons = useSeasons()
  const season = Number(seasonParam) || seasons.data?.current || currentYear
  const systems = useProjectionSystems()
  const queries = useComparisonPlayers(ids, mode === "projections" ? system : "steamer")
  const rows = queries.map((query) => query.data ? comparisonRow(query.data, kind, mode, season) : undefined)
  const name = (index: number) => queries[index]?.data?.name ?? names[ids[index]] ?? `Player ${ids[index]}`
  const reference = ids.includes(Number(referenceParam)) ? Number(referenceParam) : ids[0]
  const referenceIndex = ids.indexOf(reference)
  const groups = COMPARISON_GROUPS[kind]
  const highlights = groups.flatMap((group) => group.metrics).filter((m) =>
    (kind === "bat" ? ["WAR", "wRC+", "Offense", "Defense"] : ["WAR", "ERA", "FIP", "K/9"]).includes(m.key))
  const add = (player: PlayerSearchResult) => {
    const id = player.id ?? player.mlbam_id
    if (!id || ids.includes(id) || ids.length >= 5) return
    setNames((previous) => ({ ...previous, [id]: player.name }))
    setPlayers([...ids, id].join(","))
  }
  const selectedSystem = systems.data?.systems.find((s) => s.key === system)?.label ?? system
  const period = mode === "career" ? "Career totals" : mode === "season" ? `${season} actual season` : `${selectedSystem} projections`

  return <>
    <PageHeader title="Compare players" description="Find the differences that matter. Compare up to five players side by side." />
    <div className="mb-5 rounded-xl border bg-card p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <span className="text-sm font-medium">Players <span className="text-muted-foreground">{ids.length}/5</span></span>
        {ids.length > 0 && <Button variant="ghost" size="sm" onClick={() => setPlayers(null)}>Clear all</Button>}
      </div>
      <PlayerSearchBox onSelect={add} excludedIds={ids} disabled={ids.length >= 5}
        placeholder={ids.length >= 5 ? "Five players selected — remove one to add another" : "Search a name, then click or press Enter to add…"} className="max-w-2xl" />
      <div className="mt-3 flex flex-wrap gap-2" aria-label="Selected players">
        {ids.map((id, index) => <span key={id} className="inline-flex items-center gap-2 rounded-full border bg-muted/40 py-1 pl-3 pr-1 text-sm">
          <Link to={`/research/players/${id}`} className="hover:underline">{name(index)}</Link>
          <Button variant="ghost" size="icon-xs" aria-label={`Remove ${name(index)}`} onClick={() => setPlayers(ids.filter((selected) => selected !== id).join(","))}><X className="size-3" /></Button>
        </span>)}
      </div>
    </div>
    <FilterBar>
      <Field label="Compare"><Segmented value={kind} onChange={setKind} options={[{ value: "bat", label: "Batting" }, { value: "pit", label: "Pitching" }]} /></Field>
      <Field label="Period"><Segmented value={mode} onChange={setMode} options={[{ value: "season", label: "Actual season" }, { value: "career", label: "Career" }, { value: "projections", label: "Projections" }]} /></Field>
      {mode === "season" && <Field label="Season"><SeasonSelect value={season} onChange={(value) => setSeason(String(value))} /></Field>}
      {mode === "projections" && <Field label="Provider"><Select value={system} onValueChange={setSystem}>
        <SelectTrigger aria-label="Projection provider" className="w-44"><SelectValue /></SelectTrigger>
        <SelectContent>{(systems.data?.systems ?? [{ key: system, label: system }]).map((s) => <SelectItem key={s.key} value={s.key}>{s.label}</SelectItem>)}</SelectContent>
      </Select></Field>}
      {ids.length > 1 && <Field label="Show differences from"><Select value={String(reference)} onValueChange={setReference}>
        <SelectTrigger aria-label="Comparison reference" className="w-48"><SelectValue /></SelectTrigger>
        <SelectContent>{ids.map((id, index) => <SelectItem key={id} value={String(id)}>{name(index)}</SelectItem>)}</SelectContent>
      </Select></Field>}
    </FilterBar>
    {ids.length === 0 ? <EmptyState icon={ArrowLeftRight} title="Choose players to compare" description="Search any MLB player above. Add up to five, then explore season results, career totals, or projections." /> : <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium">{period} · {kind === "bat" ? "Batting" : "Pitching"}</span>
        <span className="text-xs text-muted-foreground">{ids.length === 1 ? "Add another player to highlight differences." : `Differences shown versus ${name(referenceIndex)}.`}</span>
      </div>
      {rows.filter(Boolean).length >= 2 && <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Key differences">
        {highlights.map((metric) => {
          const best = metricLeader(rows, metric)
          if (best === null) return null
          const leaders = rows.flatMap((row, i) => num(row?.[metric.key]) === best ? [name(i)] : [])
          const values = rows.map((row) => num(row?.[metric.key])).filter((value): value is number => value !== null)
          const spread = Math.max(...values) - Math.min(...values)
          return <div key={metric.key} className="rounded-xl border bg-card p-4">
            <div className="text-xs text-muted-foreground"><StatLabel statKey={metric.key} label={metric.label ?? metric.key} /> · {metric.direction === "low" ? "Lowest" : "Highest"}</div>
            <div className="mt-1 text-2xl font-semibold tabular">{formatValue(best, metric.format)}</div>
            <div className="mt-1 text-sm font-medium">{leaders.join(" / ")}</div>
            <div className="mt-1 text-xs text-muted-foreground">{formatValue(spread, metric.format)} separates highest and lowest</div>
          </div>
        })}
      </div>}
      <p className="mb-3 text-xs text-muted-foreground">Highlighted values lead the selected players; lower is better for ERA, FIP, pitching walk rates and batting strikeout rates. A dash means unavailable, not zero. Counting stats reflect playing time. Offense and Defense are FanGraphs runs above average, not separate WAR totals.</p>
      <div className="overflow-x-auto rounded-xl border">
        <table className="w-full border-collapse text-sm" aria-label="Player comparison">
          <thead><tr className="border-b bg-muted/60">
            <th scope="col" className="sticky left-0 z-10 min-w-40 bg-muted px-3 py-2 text-left">Metric</th>
            {ids.map((id, index) => <th key={id} scope="col" className="min-w-44 px-3 py-2 text-right align-top">
              <Link className="text-primary hover:underline" to={`/research/players/${id}`}>{name(index)}</Link>
              <div className="mt-1 text-xs font-normal text-muted-foreground">
                {queries[index].isPending ? "Loading player…" : queries[index].isError ? <button className="text-destructive underline" onClick={() => void queries[index].refetch()}>Couldn’t load · Retry</button>
                  : !rows[index] ? "No stats for this selection" : mode === "career" ? `${queries[index].data?.career[kind === "bat" ? "batting" : "pitching"]?.seasons ?? "—"} seasons` : String(rows[index]?.Team ?? "")}
              </div>
              {id === reference && ids.length > 1 && <span className="text-xs font-normal text-muted-foreground">Reference</span>}
            </th>)}
          </tr></thead>
          <tbody>{groups.map((group) => <Fragment key={group.title}>
            <tr className="border-y bg-muted/30"><th scope="colgroup" colSpan={ids.length + 1} className="px-3 py-1 text-left text-xs font-semibold uppercase tracking-wide">{group.title}</th></tr>
            {group.metrics.map((metric) => {
              const best = metricLeader(rows, metric)
              const baseline = num(rows[referenceIndex]?.[metric.key])
              return <tr key={metric.key} className="border-b last:border-0">
                <th scope="row" className="sticky left-0 bg-background px-3 py-1 text-left font-medium"><StatLabel statKey={metric.key} label={metric.label ?? metric.key} /></th>
                {ids.map((id, index) => {
                  const value = num(rows[index]?.[metric.key])
                  const delta = value !== null && baseline !== null ? value - baseline : null
                  const leading = value !== null && best !== null && value === best
                  return <td key={id} className={cn("px-3 py-1 text-right tabular", leading && "bg-primary/5 font-semibold text-primary")}>
                    <div>{formatValue(value, mode === "projections" && metric.format === "int" ? "dec1" : metric.format)}{leading && <span className="sr-only"> (best)</span>}</div>
                    {id !== reference && delta !== null && metric.key !== "IP" && <div className="text-xs font-normal text-muted-foreground">{delta > 0 ? "+" : ""}{formatValue(delta, mode === "projections" && metric.format === "int" ? "dec1" : metric.format)}{metric.format === "pct" ? " pts" : ""}</div>}
                  </td>
                })}
              </tr>
            })}
          </Fragment>)}</tbody>
        </table>
      </div>
    </>}
  </>
}
