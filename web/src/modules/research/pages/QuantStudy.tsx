import { useMemo, useState } from "react"
import { Link, useParams } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { DataTable } from "@/components/data/DataTable"
import { EmptyState } from "@/components/data/EmptyState"
import { StatCard } from "@/components/data/StatCard"
import { StatLabel } from "@/components/data/StatLabel"
import { columnsFromMeta, formatValue } from "@/components/data/columns"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useQuantStudy, type QuantCandidate, type QuantResults, type QuantStudy } from "../api"
import { Field, FilterBar, Segmented } from "../components/controls"
import { Query } from "../components/Query"
import { useParam } from "../lib"

const STUDIES = {
  breakout: { title: "Breakout Candidates", description: "Find players whose seasons resemble the years before historical breakouts." },
  regression: { title: "Regression Risk", description: "Find strong seasons that resemble historical peaks followed by substantial declines." },
}
const pct = (value: number | null) => formatValue(value, "pct")

export default function QuantStudyPage() {
  const { study: routeStudy } = useParams()
  if (routeStudy !== "breakout" && routeStudy !== "regression") return <EmptyState title="Study not found" description="Choose a study from Quant Research in the sidebar." />
  return <StudyView key={routeStudy} study={routeStudy} />
}

function StudyView({ study }: { study: QuantStudy }) {
  const [kindParam, setKind] = useParam("kind", "bat")
  const kind = kindParam === "pit" ? "pit" : "bat"
  const [seasonParam, setSeason] = useParam("season", "")
  const [neighborsParam, setNeighbors] = useParam("neighbors", "30")
  const neighbors = [10, 20, 30, 50, 100].includes(Number(neighborsParam)) ? Number(neighborsParam) : 30
  const query = useQuantStudy(study, kind, seasonParam ? Number(seasonParam) : undefined, neighbors)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const columns = useMemo(() => columnsFromMeta<QuantCandidate>([
    { key: "Name", label: "Player", format: "str" }, { key: "Team", format: "str" },
    { key: "score", label: "Similarity score", format: "pct" }, { key: "WAR", label: "Base WAR", format: "dec2" },
    { key: "Age", format: "int" }, { key: kind === "bat" ? "PA" : "IP", format: kind === "bat" ? "int" : "dec1" },
    { key: "mean_change", label: "Analog WAR change", format: "dec1" },
    { key: "events", label: "Analog events", format: "int" }, { key: "neighbors", label: "Analogs", format: "int" },
  ], { sticky: ["Name"], overrides: {
    Name: { cell: ({ row }) => <button className="text-left font-medium text-primary hover:underline" onClick={() => setSelectedId(row.original.IDfg)} aria-label={`Inspect ${row.original.Name}`}>{row.original.Name}</button> },
    score: { header: () => <StatLabel statKey="quant_similarity_score" label="Similarity score" fallbackDescription="Distance-weighted share of historical analogs that met the study’s event definition. An uncalibrated estimate, conditional on sufficient playing time next season." /> },
    mean_change: { header: () => <StatLabel statKey="quant_mean_change" label="Analog WAR change" fallbackDescription="Distance-weighted average next-season WAR change among all selected neighbors, including event and non-event examples." /> },
  } }), [kind])
  return <>
    <PageHeader title={STUDIES[study].title} description={STUDIES[study].description} />
    <FilterBar>
      <Field label="Players"><Segmented value={kind} onChange={setKind} options={[{ value: "bat", label: "Hitters" }, { value: "pit", label: "Pitchers" }]} /></Field>
      <Field label="Base season"><Select value={String(query.data?.base_season ?? (seasonParam || "latest"))} onValueChange={(value) => setSeason(value === "latest" ? null : value)}>
        <SelectTrigger aria-label="Base season" className="w-44"><SelectValue placeholder="Latest complete season" /></SelectTrigger>
        <SelectContent><SelectItem value="latest">Latest complete season</SelectItem>{query.data?.available_seasons.map((year) => <SelectItem key={year} value={String(year)}>{year} → {year + 1}</SelectItem>)}</SelectContent>
      </Select></Field>
      <Field label="Historical neighbors"><Select value={String(neighbors)} onValueChange={setNeighbors}>
        <SelectTrigger aria-label="Historical neighbors" className="w-24"><SelectValue /></SelectTrigger>
        <SelectContent>{[10, 20, 30, 50, 100].map((value) => <SelectItem key={value} value={String(value)}>{value}</SelectItem>)}</SelectContent>
      </Select></Field>
    </FilterBar>
    <Query query={query} errorTitle="Couldn't run this study">{(data) => {
      const selected = data.rows.find((row) => row.IDfg === selectedId) ?? data.rows[0]
      return <>
        <div className="mb-5 rounded-xl border bg-card p-4">
          <div className="mb-1 text-sm font-semibold">{data.base_season} → {data.target_season} · {study === "breakout" ? "Breakout" : "Regression"} definition</div>
          <p className="text-sm">{data.definition}</p>
          {study === "regression" && <p className="mt-2 text-xs text-muted-foreground">A decline of 2 WAR can still leave an elite player with an excellent season; regression here measures the size of the drop, not whether a player becomes below average.</p>}
          <p className="mt-2 text-xs text-muted-foreground">Thresholds use unrounded WAR. At least {data.minimum_workload} {data.workload} in the base season and observed following season. Predictions are conditional on returning for that workload; they do not estimate injury or retirement risk.</p>
          {data.provisional && <p className="mt-2 text-sm text-amber-700 dark:text-amber-400">Provisional base season: the current season is not yet marked complete. Training outcomes stop at {data.training_outcome_through ?? "the latest complete season"}.</p>}
        </div>
        <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Eligible candidates" value={data.rows.length} hint={`${data.base_season} base season`} />
          <StatCard label="Historical examples" value={data.training_samples.toLocaleString()} hint={`${data.training_events} observed events`} />
          <StatCard label="Historical event rate" value={pct(data.base_rate)} hint="Baseline within eligible historical seasons" />
          <StatCard label="Training outcomes through" value={data.training_outcome_through ?? "—"} hint={`${data.neighbors_requested} nearest neighbors per candidate`} />
        </div>
        {data.status !== "ready" ? <EmptyState title="More historical data needed" description="This study needs at least 30 eligible, consecutive player-season pairs. Load more seasons in Research → Data." />
          : data.rows.length === 0 ? <EmptyState title="No eligible candidates" description="No players meet the workload, WAR, and feature-coverage requirements for this selection." />
          : <>
            <p className="mb-3 text-xs text-muted-foreground">Click a player to inspect their closest historical seasons. Scores are uncalibrated similarity estimates; higher means more event-like neighbors, not a guaranteed outcome.</p>
            <DataTable key={`${study}-${kind}-${data.base_season}-${neighbors}`} columns={columns} data={data.rows} initialSorting={[{ id: "score", desc: true }]} pageSize={25} getRowId={(row) => String(row.IDfg)} searchPlaceholder="Filter candidates by name or team…" />
            {selected && <div className="mt-6 rounded-xl border bg-card p-4" aria-label="Historical analogs">
              <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                <div><h2 className="text-lg font-semibold">{selected.Name} · closest historical seasons</h2><p className="text-sm text-muted-foreground">{selected.events} of {selected.neighbors} neighbors met the event definition. Showing the closest five, including non-events.</p></div>
                <Button asChild variant="outline" size="sm"><Link to={`/research/compare?players=${[selected.IDfg, ...selected.analogs.map((a) => a.IDfg)].filter((id, i, list) => list.indexOf(id) === i).slice(0, 5).join(",")}&mode=career&kind=${kind}`}>Compare careers</Link></Button>
              </div>
              {selected.imputed_features.length > 0 && <p className="mb-3 text-xs text-muted-foreground">Missing inputs filled with historical training medians: {selected.imputed_features.join(", ")}.</p>}
              <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-muted-foreground"><th className="p-2">Historical season</th><th className="p-2">Base WAR</th><th className="p-2">Next WAR</th><th className="p-2">Change</th><th className="p-2">Outcome</th><th className="p-2">Closest inputs</th></tr></thead><tbody>
                {selected.analogs.map((analog) => <tr key={`${analog.IDfg}-${analog.Season}`} className="border-b last:border-0">
                  <td className="p-2"><Link className="text-primary hover:underline" to={`/research/players/${analog.IDfg}`}>{analog.Name}</Link> · {analog.Season} → {analog.Season + 1}</td>
                  <td className="p-2 tabular">{analog.WAR.toFixed(1)}</td><td className="p-2 tabular">{analog.next_WAR.toFixed(1)}</td><td className="p-2 tabular">{analog.change > 0 ? "+" : ""}{analog.change.toFixed(1)}</td>
                  <td className="p-2">{analog.event ? "Met definition" : "Did not meet definition"}</td><td className="p-2 text-xs">{analog.closest_features.join(", ")}</td>
                </tr>)}
              </tbody></table></div>
            </div>}
          </>}
        <Validation data={data} />
        <details className="mt-6 rounded-xl border p-4"><summary className="cursor-pointer font-semibold">Methodology & limitations</summary>
          <div className="mt-3 space-y-3 text-sm text-muted-foreground">
            <p>{data.model}. Features: {data.features.join(", ")}. At least eight inputs must be present. Missing inputs use medians learned only from the training set, followed by training-set standardization and Euclidean distance.</p>
            <p>The score weights each neighbor by 1 / (1 + distance). Both events and non-events train the classifier. A candidate’s own historical seasons are excluded from their neighbors. Smaller neighbor counts are more sensitive to individual examples.</p>
            <p>Validation trains separately for each year using only outcomes available by that base year, then evaluates the following year. Brier score measures squared prediction error; lower is better. The baseline always predicts the training set’s event rate.</p>
            <ul className="list-disc space-y-2 pl-5">{data.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
            <p>Data: stored FanGraphs season totals, 2002 onward. No projection feeds are used as training outcomes.</p>
            <a className="text-primary underline" href="https://scikit-learn.org/stable/modules/neighbors.html" target="_blank" rel="noreferrer">About nearest-neighbor classification</a>
          </div>
        </details>
      </>
    }}</Query>
  </>
}

function Validation({ data }: { data: QuantResults }) {
  const total = data.validation.reduce((sum, fold) => sum + fold.samples, 0)
  const model = total ? data.validation.reduce((sum, fold) => sum + fold.brier * fold.samples, 0) / total : null
  const baseline = total ? data.validation.reduce((sum, fold) => sum + fold.baseline_brier * fold.samples, 0) / total : null
  return <section className="mt-6" aria-label="Historical validation">
    <h2 className="mb-2 text-lg font-semibold">Walk-forward validation</h2>
    <p className="mb-3 text-sm text-muted-foreground">{model === null || baseline === null ? "Not enough earlier seasons for a held-out evaluation." : `Across ${total} held-out player-seasons, model Brier ${model.toFixed(4)} versus baseline ${baseline.toFixed(4)}. ${model < baseline ? `Historical error was ${((baseline - model) / baseline * 100).toFixed(1)}% lower; this does not establish statistical significance.` : "The model did not beat the historical-rate baseline; treat rankings as exploratory."}`}</p>
    {data.validation.length > 0 && <div className="overflow-x-auto rounded-xl border"><table className="w-full text-sm"><thead><tr className="border-b bg-muted/40 text-left"><th className="p-3">Outcome year</th><th className="p-3">Held-out examples</th><th className="p-3">Event rate</th><th className="p-3">Model Brier ↓</th><th className="p-3">Baseline Brier ↓</th><th className="p-3">Top-ranked event rate</th></tr></thead><tbody>
      {data.validation.map((fold) => <tr key={fold.outcome_season} className="border-b last:border-0"><td className="p-3">{fold.outcome_season}</td><td className="p-3">{fold.samples}</td><td className="p-3">{pct(fold.event_rate)}</td><td className="p-3">{fold.brier.toFixed(4)}</td><td className="p-3">{fold.baseline_brier.toFixed(4)}</td><td className="p-3">{pct(fold.top_event_rate)} of top {fold.top_count}</td></tr>)}
    </tbody></table></div>}
  </section>
}
