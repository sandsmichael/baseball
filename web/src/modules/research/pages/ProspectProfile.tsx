import { GradeSourceSelect, useGradeSource } from "../components/GradeSource"
import { PlayerSeasonHistory } from "../components/PlayerSeasonHistory"
import { PipelineReport } from "../components/PipelineReport"
import { Link, useLocation, useParams, useSearchParams } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { formatValue } from "@/components/data/columns"
import { useProspectProfile } from "../api"
import { ProspectWatchButton } from "../components/ProspectWatchButton"
import { Query } from "../components/Query"

export default function ProspectProfile() {
  const [gradeSource] = useGradeSource()
  const { id = "" } = useParams()
  const [params] = useSearchParams()
  const season = params.get("season")
  const saved = useLocation().pathname.includes("/watchlist/")
  const listId = saved ? params.get("list") ?? "prospects" : "prospects"
  const query = useProspectProfile(id, season ? Number(season) : undefined, saved, listId)
  return <Query query={query} errorTitle="Couldn't load prospect">{({ player, season, tools }) => <>
    <Link to={`/research/prospects/values?season=${season}&kind=${params.get("kind") === "pit" ? "pit" : "bat"}`} className="mb-4 inline-block text-sm text-primary hover:underline">← Prospects</Link>
    <PageHeader title={player.Name} description={[player.Team, player.Pos, `Age ${formatValue(player.Age, "dec1")}`, player.Level, String(season)].filter(Boolean).join(" · ")} />
    <div className="mb-5 flex flex-wrap items-center gap-3">
      <ProspectWatchButton id={id} season={season} name={player.Name} listId={listId} />
      <Link className="text-sm text-primary hover:underline" to={`/collectables/watchlist?list=${encodeURIComponent(listId)}`}>View watchlist</Link>
      {saved && <span className="text-sm text-muted-foreground">Saved snapshot · <Link className="text-primary hover:underline" to={`/research/prospects/players/${encodeURIComponent(id)}?season=${season}`}>View source profile</Link></span>}
    </div>
    <div className="mb-4"><GradeSourceSelect /></div>
    {gradeSource === "fangraphs" ? <dl className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-5">
      {[["Overall rank", player.overall_rank], ["Org rank", player.org_rank], ["Future value", player.FV], ["ETA", player.ETA], ["Risk", player.Risk]].map(([label, value]) => <div key={label} className="rounded-lg border p-3"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="mt-1 text-xl font-semibold">{value ?? "—"}</dd></div>)}
    </dl> : <div className="mb-6"><PipelineReport id={id} season={season} listId={saved ? listId : undefined} /></div>}
    <PlayerSeasonHistory id={id} prospect season={season} listId={saved ? listId : undefined} pitcher={/^(?:LHP|RHP|SP|RP|P)$/.test(player.Pos ?? "")} />
    {gradeSource === "fangraphs" && <section className="mb-6 rounded-xl border p-4">
      <h2 className="mb-3 text-lg font-semibold">FanGraphs scouting tools</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{tools.map((tool) => { const [current, future] = tool.grades.split("/"); return <div key={tool.key} className="rounded-lg bg-muted/50 p-3"><h3 className="text-sm font-medium">{tool.label}</h3><div className="mt-2 flex gap-6 text-sm"><span>Current <strong>{current?.trim() || "—"}</strong></span><span>Future <strong>{future?.trim() || "—"}</strong></span></div></div> })}</div>
    </section>}
    {gradeSource === "fangraphs" && <article className="mb-6 rounded-xl border p-5">
      <h2 className="text-lg font-semibold">FanGraphs scouting report</h2>
      <p className="mb-4 text-xs text-muted-foreground">{season} prospect board · <a href={player.source_url} target="_blank" rel="noreferrer" className="text-primary hover:underline">Read at FanGraphs ↗</a></p>
      <div className="max-w-4xl whitespace-pre-wrap break-words text-sm leading-7">{player.scouting_report || "No scouting report published for this player on the selected board."}</div>
    </article>}
  </>}</Query>
}
