import type { ReactNode } from "react"
import { cn } from "@/lib/utils"
import type { RosterPlayer } from "../api"
import { rosterSections } from "../lib"
import { SlotBadge, StatusBadge } from "./common"

interface RosterTableProps {
  players: RosterPlayer[]
  /** Right-hand cell per row. */
  actions?: (p: RosterPlayer) => ReactNode
  /** Extra classes per row (e.g. highlight swap targets). */
  rowClassName?: (p: RosterPlayer) => string | undefined
  onRowClick?: (p: RosterPlayer) => void
  className?: string
}

/** Grouped roster table; used read-only (opponent) or with per-row actions. */
export function RosterTable({ players, actions, rowClassName, onRowClick, className }: RosterTableProps) {
  const sections = rosterSections(players)
  const cols = actions ? 5 : 4
  return (
    <div className={cn("overflow-x-auto rounded-lg border", className)}>
      <table className="w-full text-sm">
        <thead className="bg-muted text-xs text-muted-foreground">
          <tr className="border-b">
            <th className="w-14 px-3 py-2 text-left font-medium">Slot</th>
            <th className="px-2 py-2 text-left font-medium">Player</th>
            <th className="hidden px-2 py-2 text-left font-medium sm:table-cell">Team</th>
            <th className="px-2 py-2 text-left font-medium">Status</th>
            {actions && <th className="px-3 py-2 text-right font-medium">Actions</th>}
          </tr>
        </thead>
        {sections.map((s) => (
          <tbody key={s.title}>
            <tr className="border-b bg-muted/40">
              <td colSpan={cols} className="px-3 py-1 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
                {s.title} <span className="tabular font-normal">· {s.rows.length}</span>
              </td>
            </tr>
            {s.rows.map((p) => (
              <tr
                key={p.player_key + p.slot}
                onClick={onRowClick ? () => onRowClick(p) : undefined}
                className={cn("border-b transition-colors last:border-0 hover:bg-muted/40", onRowClick && "cursor-pointer", rowClassName?.(p))}
              >
                <td className="px-3 py-1.5">
                  <SlotBadge slot={p.slot} />
                </td>
                <td className="px-2 py-1.5">
                  <div className="font-medium">{p.name}</div>
                  <div className="text-xs text-muted-foreground sm:hidden">
                    {p.team} · {p.positions}
                  </div>
                </td>
                <td className="hidden px-2 py-1.5 text-muted-foreground sm:table-cell">
                  {p.team} <span className="text-xs">· {p.positions}</span>
                </td>
                <td className="px-2 py-1.5">
                  <StatusBadge status={p.status} />
                </td>
                {actions && <td className="px-3 py-1.5 text-right whitespace-nowrap">{actions(p)}</td>}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  )
}
