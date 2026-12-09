import { useState, type ReactNode } from "react"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { GradeSourceSelect, useGradeSource } from "./GradeSource"
import { PipelineReport } from "./PipelineReport"

export function ProspectReportDialog({ id, name, season, sourceUrl, report, children, preview = false }: {
  id: string; name: string; season: number; sourceUrl: string; report?: string | null; children?: ReactNode; preview?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [provider] = useGradeSource()
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild>
      <button type="button" className={preview ? "block w-full truncate text-left hover:text-primary focus-visible:outline-2" : "text-sm font-medium text-primary underline underline-offset-4 focus-visible:outline-2"}
        aria-label={`Read scouting reports for ${name}`} onClick={event => event.stopPropagation()}>
        {preview ? provider === "pipeline" ? "View MLB Pipeline report and grades" : report?.trim().replace(/\s+/g, " ") || "View scouting reports" : "Scouting reports"}
      </button>
    </DialogTrigger>
    <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-3xl" onClick={event => event.stopPropagation()}>
      <DialogHeader className="pr-8">
        <DialogTitle>{name} — scouting reports</DialogTitle>
        <DialogDescription>{season} prospect reports and scouting grades by provider.</DialogDescription>
      </DialogHeader>
      <GradeSourceSelect />
      {provider === "fangraphs" ? <>
        {children}
        <div className="whitespace-pre-wrap break-words text-sm leading-7">{report?.trim() || "No FanGraphs report published for this player and season."}</div>
        <a className="text-sm text-primary underline" href={sourceUrl} target="_blank" rel="noreferrer">Read at FanGraphs ↗</a>
      </> : <PipelineReport id={id} season={season} enabled={open} />}
    </DialogContent>
  </Dialog>
}
