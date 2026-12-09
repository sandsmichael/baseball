import { useMemo } from "react"
import { DataTable } from "@/components/data/DataTable"
import { columnsFromMeta } from "@/components/data/columns"
import { usePitchArsenal, useSeasons, type StatRow } from "../api"
import { useParam } from "../lib"
import { Field, FilterBar, SeasonSelect, Segmented, CommitNumberInput } from "./controls"
import { Query } from "./Query"

const GROUPS = [
  { value: "mix", label: "Usage & velocity" },
  { value: "results", label: "Whiffs & run value" },
  { value: "contact", label: "Contact allowed" },
  { value: "all", label: "All stats" },
]
const KEYS: Record<string, string[]> = {
  mix: ["pitches", "pitch_usage", "velocity", "spin", "pa"],
  results: ["pitches", "pitch_usage", "pa", "whiff_percent", "k_percent", "put_away", "run_value", "run_value_per_100"],
  contact: ["pitches", "pa", "ba", "est_ba", "slg", "est_slg", "woba", "est_woba", "hard_hit_percent"],
}
export function PitchArsenal() {
  const seasons = useSeasons()
  const [year, setYear] = useParam("season", "")
  const [pitch, setPitch] = useParam("pitch", "all")
  const [minimum, setMinimum] = useParam("min_pitches", "100")
  const [view, setView] = useParam("arsenal_view", "mix")
  const query = usePitchArsenal(year ? Number(year) : undefined, pitch, Number(minimum) || 0)
  const columns = useMemo(() => columnsFromMeta<StatRow>((query.data?.columns ?? []).filter(c =>
    ["Name", "team_name_alt", "pitch_name"].includes(c.key) || view === "all" || (KEYS[view] ?? KEYS.mix).includes(c.key)), {
    links: { Name: row => row.mlbam_id ? `/research/players/${row.mlbam_id}` : null }, sticky: ["Name"],
  }), [query.data?.columns, view])
  return <>
    <FilterBar>
      <Field label="Season"><SeasonSelect min={2015} value={year ? Number(year) : query.data?.season ?? seasons.data?.default} onChange={v => setYear(String(v))} /></Field>
      <Field label="Pitch type"><select aria-label="Pitch type" className="h-9 rounded-md border bg-background px-2 text-sm" value={pitch} onChange={e => setPitch(e.target.value)}><option value="all">All pitches</option>{query.data?.pitch_types.map(p => <option key={p.value} value={p.value}>{p.label}</option>)}</select></Field>
      <Field label="Min pitches"><CommitNumberInput value={Number(minimum) || 0} onCommit={v => setMinimum(String(v ?? 0))} ariaLabel="Minimum pitches" className="w-28" /></Field>
      <Field label="Arsenal stats"><Segmented value={view} onChange={setView} options={GROUPS} /></Field>
    </FilterBar>
    <p className="mb-3 text-xs text-muted-foreground">Baseball Savant · one row per pitcher and pitch type · velocity in mph, spin in rpm. Minimum applies to that pitch type. Contact stats are results allowed; missing measurements show a dash.</p>
    <Query query={query} errorTitle="Couldn't load pitch arsenal">{data => <DataTable key={`${data.season}-${pitch}-${view}`} columns={columns} data={data.rows} pageSize={100} getRowId={row => `${row.mlbam_id}-${row.pitch_type}`} searchPlaceholder="Search pitchers, teams or pitches…" toolbar={<span className="text-xs text-muted-foreground">{data.season}{data.refreshing && <span role="status"> · Updating pitch data…</span>}</span>} emptyMessage="No pitches meet these filters. Try lowering the minimum." />}</Query>
  </>
}
