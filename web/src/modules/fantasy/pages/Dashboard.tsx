import { useIsFetching, useQueryClient } from "@tanstack/react-query"
import { RotateCw, Trophy } from "lucide-react"
import { EmptyState } from "@/components/data/EmptyState"
import { PageHeader } from "@/components/layout/PageHeader"
import { Button } from "@/components/ui/button"
import { fk, refreshQueries, useLeagues, useYahooConfigured } from "../api"
import { AlertsPanel } from "../components/AlertsPanel"
import { AutoStartButton } from "../components/AutoStart"
import { CacheStatus, QueryView } from "../components/common"
import { LeagueCards, LeagueCardsSkeleton } from "../components/LeagueCards"
import { RostersMatrix } from "../components/RostersMatrix"
import { TopAvailable } from "../components/TopAvailable"
import { Upgrades } from "../components/Upgrades"
import { YahooGate } from "../components/YahooGate"

function RefreshAll() {
  const qc = useQueryClient()
  const configured = useYahooConfigured()
  const fetching = useIsFetching({ queryKey: fk.all }) > 0
  return (
    <Button variant="outline" size="sm" disabled={fetching || !configured} onClick={() => void refreshQueries(qc, fk.all)}>
      <RotateCw className={fetching ? "animate-spin" : undefined} />
      Refresh all
    </Button>
  )
}

function DashboardBody() {
  const leagues = useLeagues()
  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-medium text-muted-foreground">Your leagues</h2>
          <CacheStatus query={leagues} />
        </div>
        <QueryView
          query={leagues}
          loading={<LeagueCardsSkeleton />}
          isEmpty={(d) => d.leagues.length === 0}
          empty={<EmptyState icon={Trophy} title="No leagues" description="Your Yahoo account has no MLB leagues this season." />}
        >
          {(d) => <LeagueCards leagues={d.leagues} />}
        </QueryView>
      </section>
      <AlertsPanel />
      <div className="grid gap-6 2xl:grid-cols-2">
        <TopAvailable />
        <Upgrades />
      </div>
      <RostersMatrix />
    </div>
  )
}

export default function FantasyDashboard() {
  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Every league at a glance — standings, lineup alerts, waiver targets and rosters."
        actions={
          <>
            <RefreshAll />
            <AutoStartButton />
          </>
        }
      />
      <YahooGate>
        <DashboardBody />
      </YahooGate>
    </>
  )
}
