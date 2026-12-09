import { useMemo } from "react"
import { Link } from "react-router"
import type { ColumnDef } from "@tanstack/react-table"
import { DataTable } from "@/components/data/DataTable"
import { ProspectReportDialog } from "./ProspectReportDialog"
import type { ProspectRow } from "../api"

export function ProspectReports({ rows, season, kind }: { rows: ProspectRow[]; season: number; kind: string }) {
  const columns = useMemo<ColumnDef<ProspectRow>[]>(() => [
    {
      accessorKey: "Name", header: "Player", meta: { className: "w-32 sm:w-44" },
      cell: ({ row }) => <Link className="block truncate text-primary hover:underline" to={`/research/prospects/players/${encodeURIComponent(row.original.prospect_id)}?season=${season}&kind=${kind}`}>{row.original.Name}</Link>,
    },
    { accessorKey: "Team", header: "Org", meta: { className: "w-16" } },
    {
      accessorKey: "scouting_report", header: "Scouting reports · FanGraphs / MLB Pipeline", enableSorting: false,
      cell: ({ row }) => {
        const player = row.original
        return <ProspectReportDialog id={player.prospect_id} name={player.Name} season={season}
          sourceUrl={player.source_url} report={player.scouting_report} preview />
      },
    },
  ], [season, kind])
  return <section aria-label="Prospect scouting reports">
    <DataTable className="[&_table]:table-fixed" columns={columns} data={rows} pageSize={25} getRowId={row => row.prospect_id} searchPlaceholder="Search prospects or reports…" />
  </section>
}
