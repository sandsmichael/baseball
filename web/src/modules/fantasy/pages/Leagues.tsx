import { Trophy } from "lucide-react"
import { EmptyState } from "@/components/data/EmptyState"
import { PageHeader } from "@/components/layout/PageHeader"
import { useLeagues } from "../api"
import { CacheStatus, QueryView } from "../components/common"
import { LeagueCards, LeagueCardsSkeleton } from "../components/LeagueCards"
import { YahooGate } from "../components/YahooGate"

function LeaguesBody() {
  const q = useLeagues()
  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <CacheStatus query={q} />
      </div>
      <QueryView
        query={q}
        loading={<LeagueCardsSkeleton />}
        isEmpty={(d) => d.leagues.length === 0}
        empty={<EmptyState icon={Trophy} title="No leagues" description="Your Yahoo account has no MLB leagues this season." />}
      >
        {(d) => <LeagueCards leagues={d.leagues} />}
      </QueryView>
    </div>
  )
}

export default function Leagues() {
  return (
    <>
      <PageHeader title="Leagues" description="Your Yahoo leagues for the current season — pick one to manage it." />
      <YahooGate>
        <LeaguesBody />
      </YahooGate>
    </>
  )
}
