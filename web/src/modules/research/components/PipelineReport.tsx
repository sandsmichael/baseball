import { Button } from "@/components/ui/button"
import { errorText } from "@/lib/api"
import { usePipelineReport } from "../api"

export function PipelineReport({ id, season, enabled = true, listId }: { id: string; season: number; enabled?: boolean; listId?: string }) {
  const query = usePipelineReport(id, season, enabled, listId)
  if (!enabled) return null
  if (query.isPending) return <p role="status" className="text-sm text-muted-foreground">Loading MLB Pipeline report and grades…</p>
  if (query.isError) return <div role="alert" className="space-y-2 text-sm"><p>{errorText(query.error)}</p><Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry MLB Pipeline</Button></div>
  const data = query.data
  const player = data.player
  if (!player) return <p className="text-sm text-muted-foreground">{data.status === "ambiguous"
    ? "Multiple MLB Pipeline players match this prospect. A report is not shown until the identity can be confirmed."
    : `No matching prospect was found on MLB Pipeline’s ${data.season} Top 100 or this organization’s Top 30.`} <a className="text-primary underline" href={data.source_url} target="_blank" rel="noreferrer">Open MLB Pipeline ↗</a></p>
  const fetched = Object.values(data.retrieved_at).filter((value): value is string => !!value).sort()[0]
  return <div className="space-y-4">
    <p className="text-xs text-muted-foreground">{data.season} MLB Pipeline · {player.Name} · {[player.Team, player.Pos].filter(Boolean).join(" · ")}{fetched ? ` · Retrieved ${new Date(fetched).toLocaleDateString()}` : ""}</p>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {[["Overall grade", player.overall_grade], ["Overall rank", player.overall_rank], ["Organization rank", player.org_rank], ["ETA", player.ETA]].map(([label, value]) => <div key={label} className="rounded-lg border p-3"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="mt-1 text-lg font-semibold">{value ?? "—"}</dd></div>)}
    </dl>
    <section className="space-y-2" aria-label="MLB Pipeline projected tool grades">
      <h3 className="text-sm font-semibold">Projected tool grades · 20–80 scale</h3>
      {Object.keys(player.grades).length ? <dl className="flex flex-wrap gap-2">{Object.entries(player.grades).map(([name, grade]) => <div key={name} className="rounded-md bg-muted/40 px-3 py-2"><dt className="text-xs text-muted-foreground">{name}</dt><dd className="font-semibold tabular-nums">{grade}</dd></div>)}</dl> : <p className="text-sm text-muted-foreground">No grades published for this season.</p>}
      <p className="text-xs text-muted-foreground">MLB Pipeline’s own overall and tool grades; kept separate from FanGraphs FV and present/future grades.</p>
    </section>
    <div className="whitespace-pre-wrap break-words text-sm leading-7">{player.scouting_report || `No written MLB Pipeline report published for ${data.season}. Reports from other years are not substituted.`}</div>
    <a className="text-sm text-primary underline" href={player.source_url} target="_blank" rel="noreferrer">Read at MLB Pipeline ↗</a>
  </div>
}
