import { useSyncExternalStore } from "react"
import { useQuery } from "@tanstack/react-query"
import { api, errorText } from "@/lib/api"
import { Button } from "@/components/ui/button"
import type { GradeSource, PipelineGrades } from "../gradeSource"

const key = "baseball:grade-source"
const event = "baseball-grade-source"
const read = (): GradeSource => { try { return localStorage.getItem(key) === "pipeline" ? "pipeline" : "fangraphs" } catch { return "fangraphs" } }
const subscribe = (callback: () => void) => {
  window.addEventListener(event, callback)
  window.addEventListener("storage", callback)
  return () => { window.removeEventListener(event, callback); window.removeEventListener("storage", callback) }
}
export function useGradeSource() {
  const source = useSyncExternalStore(subscribe, read, () => "fangraphs" as GradeSource)
  return [source, (value: GradeSource) => { localStorage.setItem(key, value); window.dispatchEvent(new Event(event)) }] as const
}

export function GradeSourceSelect() {
  const [source, setSource] = useGradeSource()
  return <div className="space-y-1">
    <p className="text-xs font-medium text-muted-foreground">Grade source</p>
    <div role="group" aria-label="Grade source" className="flex gap-1">
      {([['fangraphs', 'FanGraphs'], ['pipeline', 'MLB Pipeline']] as const).map(([value, label]) => <Button key={value} type="button" size="sm" variant={source === value ? "default" : "outline"} aria-pressed={source === value} onClick={() => setSource(value)}>{label}</Button>)}
    </div>
  </div>
}

export const usePipelineGrades = (season?: number, enabled = false, listId?: string) => useQuery({
  queryKey: ["research", "pipeline-grades", season, listId],
  queryFn: ({ signal }) => api.get<{ rows: Record<string, { status: string; player: PipelineGrades | null }> }>("/research/prospects/pipeline-grades", { season, list_id: listId }, { signal }),
  enabled: enabled && (!!season || !!listId),
  staleTime: 60 * 60_000,
  retry: false,
})

export function GradeSourceStatus({ query }: { query: ReturnType<typeof usePipelineGrades> }) {
  if (query.isPending) return <p role="status" className="text-xs text-muted-foreground">Loading MLB Pipeline grades…</p>
  if (query.isError) return <p role="alert" className="text-sm">{errorText(query.error)} <Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry grades</Button></p>
  const unavailable = Object.values(query.data.rows).some(row => row.status === "unavailable")
  return <p className="text-xs text-muted-foreground">MLB Pipeline projected grades and overall grade. Missing matches or grades show a dash; current grades are not published.{unavailable && <> Some boards could not be loaded. <Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry grades</Button></>}</p>
}
