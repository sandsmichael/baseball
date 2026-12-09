import { ArrowLeftRight, Minus, Plus } from "lucide-react"
import { useParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { useTransactions, type Transaction } from "../../api"
import { CacheStatus, QueryView, ToneBadge } from "../../components/common"

function TxnCard({ t }: { t: Transaction }) {
  const trade = t.type.includes("trade")
  return (
    <li className="flex flex-col gap-2 rounded-lg border bg-card p-3 sm:flex-row sm:items-start sm:gap-4">
      <div className="flex shrink-0 items-center gap-2 sm:w-36 sm:flex-col sm:items-start">
        <ToneBadge tone={trade ? "accent" : "warn"}>{trade ? "Trade" : "Waiver claim"}</ToneBadge>
        <span className="text-xs text-muted-foreground capitalize">{t.status}</span>
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        {t.adds.map((p) => (
          <div key={`a-${p.name}`} className="flex items-center gap-1.5 text-sm">
            <Plus className="size-3.5 text-emerald-600" />
            <span className="font-medium">{p.name}</span>
            <span className="text-xs text-muted-foreground">
              {p.team} · {p.positions}
            </span>
          </div>
        ))}
        {t.drops.map((p) => (
          <div key={`d-${p.name}`} className="flex items-center gap-1.5 text-sm">
            <Minus className="size-3.5 text-red-600" />
            <span className="text-muted-foreground">{p.name}</span>
            <span className="text-xs text-muted-foreground">
              {p.team} · {p.positions}
            </span>
          </div>
        ))}
      </div>
      <dl className="flex shrink-0 gap-4 text-xs sm:flex-col sm:gap-0.5 sm:text-right">
        {t.date && <div className="text-muted-foreground">{t.date}</div>}
        {trade && t.team_name && <div>with {t.team_name}</div>}
        {t.faab_bid != null && <div className="tabular font-medium">FAAB ${t.faab_bid}</div>}
        {t.waiver_priority != null && <div className="tabular text-muted-foreground">Priority #{t.waiver_priority}</div>}
      </dl>
    </li>
  )
}

export default function LeagueTransactions() {
  const { leagueId = "" } = useParams()
  const q = useTransactions(leagueId)
  return (
    <div className="space-y-3">
      <div className="flex items-center">
        <p className="text-xs text-muted-foreground">Your pending waiver claims and trade proposals.</p>
        <CacheStatus query={q} className="ml-auto" />
      </div>
      <QueryView
        query={q}
        isEmpty={(d) => d.transactions.length === 0}
        empty={<EmptyState icon={ArrowLeftRight} title="Nothing pending" description="No open waiver claims or trade proposals." />}
      >
        {(d) => (
          <ul className="space-y-2">
            {d.transactions.map((t) => (
              <TxnCard key={t.transaction_key} t={t} />
            ))}
          </ul>
        )}
      </QueryView>
    </div>
  )
}
