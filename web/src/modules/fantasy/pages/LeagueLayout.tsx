import { Outlet, useLocation, useNavigate, useParams } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { RouteTabs, type RouteTab } from "@/components/layout/RouteTabs"
import { useLeagueLookup } from "../api"
import { ScoringBadge } from "../components/common"
import { Picker } from "../components/Pickers"
import { YahooGate } from "../components/YahooGate"
import { shortLeague } from "../lib"

const TABS: RouteTab[] = [
  { label: "Roster", to: "roster" },
  { label: "Lineup", to: "lineup" },
  { label: "Standings", to: "standings" },
  { label: "Matchup", to: "matchup" },
  { label: "Waivers", to: "waivers" },
  { label: "Transactions", to: "transactions" },
]

function LeagueSwitcher({ leagueId }: { leagueId: string }) {
  const { leagues } = useLeagueLookup()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  if (leagues.length < 2) return null
  const tab = pathname.split("/").pop() ?? "roster"
  return (
    <Picker
      label="League"
      value={leagueId}
      onChange={(id) => navigate(`/fantasy/leagues/${id}/${tab}`)}
      options={leagues.map((l) => ({ value: l.league_id, label: `${l.team_name} · ${shortLeague(l.name)}` }))}
      className="max-w-72"
    />
  )
}

export default function LeagueLayout() {
  const { leagueId = "" } = useParams()
  const league = useLeagueLookup().byId(leagueId)
  return (
    <>
      <PageHeader
        eyebrow={league ? shortLeague(league.name) : `League ${leagueId}`}
        title={league?.team_name ?? "League"}
        description={
          league ? (
            <span className="flex flex-wrap items-center gap-2">
              <ScoringBadge method={league.scoring_method} />
              <span>{league.num_teams} teams</span>
              <span className="text-muted-foreground/60">·</span>
              <span>ID {league.league_id}</span>
            </span>
          ) : (
            "Roster, lineup, standings, matchup, waivers and transactions."
          )
        }
        actions={<LeagueSwitcher leagueId={leagueId} />}
      >
        <RouteTabs tabs={TABS} />
      </PageHeader>
      <YahooGate>
        <Outlet />
      </YahooGate>
    </>
  )
}
