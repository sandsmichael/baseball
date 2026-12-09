import { playerProfileHref } from "./PlayerProfileLink"
import { QueryMethodology, QueryToolbar, QueryScanProgress, useScanProgress } from "./QueryUi"
import { money } from "./priceFormatting"
import { GradeSourceSelect, GradeSourceStatus, useGradeSource, usePipelineGrades } from "../research/components/GradeSource"
import { withGradeSource, type GradeSource } from "../research/gradeSource"
import { ProspectReportDialog } from "../research/components/ProspectReportDialog"
import { ChartScatter, ExternalLink, Search } from "lucide-react"
import { Link } from "react-router"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { api, errorText } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import ProspectPriceScatter from "./ProspectPriceScatter"
import { QueryResultsTable, numericGrade, type QueryColumn } from "./QueryResultsTable"
import { readQuerySession, writeQuerySession } from "./querySessionCache"
import { queryDescription } from "./queryDescription"
import { passesListingChecks } from "./listingChecks"
import { filterQueryListings, latestPricing, auctionSerials, auctionSerialMedians } from "./queryScatterData"
import { CardTile } from "./CardTile"
import { ProspectPriceHistory } from "./ProspectPriceHistory"
import type { Listing } from "./api"

import type { ProspectQuery } from "./ProspectQueries"
import { priceBuckets, bucketPrice, type Pricing } from "./prospectPricing"
const SCOUTING_TOOLS = [
  ["Hit", "Hit"], ["Game", "Game power"], ["Raw", "Raw power"], ["Spd", "Speed"], ["Fld", "Fielding"],
  ["FB", "Fastball"], ["SL", "Slider"], ["CB", "Curveball"], ["CH", "Changeup"],
  ["SPL", "Splitter"], ["CT", "Cutter"], ["CMD", "Command"], ["Arm", "Arm"], ["SWP", "Sweeper"],
] as const
type ScoutingTool = typeof SCOUTING_TOOLS[number][0]
export type Player = Partial<Record<ScoutingTool, string | number | null>> & { prospect_id: string; season?: number; Name: string; Team: string; Pos: string | null; FV?: string | number | null; scouting_report?: string | null; source_path?: string | null; overall_rank: number | null; org_rank: number | null; first_bowman_year: number | null; median_499?: Pricing | null; pricing?: Pricing | null; WAR?: number; leaderboard_kind?: "batting" | "pitching"; batting_rank?: number; pitching_rank?: number }
export type ReviewedListing = Listing & { serial?: number; is_499: boolean; price_grade: "raw" | "psa9" | "psa10" | null; review: { evidence: string[]; sources: string[]; checks?: { label: string; passed: boolean; warning?: boolean; detail?: string }[]; method: string; year_verified: boolean; rookie_eligible?: boolean; rc_logo_verified?: boolean; year_plus_one?: boolean; year_warning?: boolean; expected_year: number | null; listing_year: number | null } }
type Result = { median_499?: Pricing | null; pricing?: Pricing; expected_year: number | null; rows: ReviewedListing[]; review_summary: { candidates: number; passed: number; rejected: number; unverified: number; unavailable: number; reasons: Record<string, number> }; possibly_truncated: boolean; fetched_at: string }

type QuerySession = { season: number; results: Record<string, Result> }
function isQuerySession(value: unknown): value is QuerySession {
  if (!value || typeof value !== "object") return false
  const session = value as QuerySession
  return Number.isInteger(session.season) && !!session.results && typeof session.results === "object" && !Array.isArray(session.results) &&
    Object.values(session.results).every(result => result && Array.isArray(result.rows) && result.rows.every(row => row && typeof row.item_id === "string" && typeof row.title === "string" && !!row.review) &&
      !!result.review_summary && Number.isFinite(Date.parse(result.fetched_at)))
}

export function ProspectCards({ queryId = "top-prospects", hours = 24, queryControls }: { queryId?: ProspectQuery; hours?: number; queryControls?: ReactNode }) {
  const [gradeSource] = useGradeSource()
  const cosmic = queryId === "cosmic-war100"
  const auctions = queryId === "fv45"
  const endpoint = cosmic ? "cosmic-cards" : auctions ? "prospect-auctions" : "prospect-cards"
  const queryKey = cosmic ? ["collectables", "cosmic-war100"] : auctions ? ["collectables", "auction-prospects", hours] : ["collectables", "top-prospects"]
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const client = useQueryClient()
  const board = useQuery({ queryKey, queryFn: ({ signal }) => api.get<{ season: number; source_url: string; rows: Player[]; min_pa?: number; min_ip?: number; pitching_source_url?: string }>(`/collectables/${endpoint}`, auctions ? { hours } : undefined, { signal }), retry: false })
  const pipeline = usePipelineGrades(board.data?.season, gradeSource === "pipeline" && !cosmic)
  const [scanSession, setScanSession] = useState<QuerySession>(() => readQuerySession([queryId, hours], isQuerySession)?.data ?? { season: 0, results: {} })
  const results = board.data?.season === scanSession.season ? scanSession.results : {}
  const [cachedIds, setCachedIds] = useState(() => new Set(Object.keys(scanSession.results)))
  const [cacheAvailable, setCacheAvailable] = useState(true)
  const lastSavedSession = useRef(scanSession)
  useEffect(() => {
    // Restoring or viewing a saved scan must not overwrite a newer scan from another tab.
    if (scanSession === lastSavedSession.current) return
    lastSavedSession.current = scanSession
    let active = true
    if (scanSession.season) void writeQuerySession([queryId, hours], scanSession).then(available => {
      if (active) setCacheAvailable(available)
    })
    return () => { active = false }
  }, [queryId, hours, scanSession])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const scanProgress = useScanProgress()
  const [running, setRunning] = useState(false)
  const [gradeFilter, setGradeFilter] = useState("all")
  const [playerSearch, setPlayerSearch] = useState("")
  const [excludePitchers, setExcludePitchers] = useState(true)
  const [activeListingsOnly, setActiveListingsOnly] = useState(false)
  const normalize = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
  const searchTerms = normalize(playerSearch).split(/\s+/).filter(Boolean)
  const allPlayers = board.data?.rows ?? []
  const buckets = priceBuckets(cosmic, [...allPlayers.map(player => player.pricing), ...Object.values(results).map(result => result.pricing)])
  const players = allPlayers.filter(player =>
    searchTerms.every(term => normalize(player.Name).includes(term)) &&
    (!excludePitchers || !/(?:^|[\s/,-])(?:LHP|RHP|SP|RP|P|MIRP|SIRP)(?:$|[\s/,-])/i.test(player.Pos ?? "")),
  )
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  async function scan(retry = false) {
    if (!board.data || controller.current) return
    const abort = new AbortController()
    controller.current = abort
    const scanPlayers = players.filter(p => !retry || errors[p.prospect_id] || results[p.prospect_id]?.review_summary.unavailable)
    const season = board.data.season
    setCachedIds(new Set(Object.keys(results)))
    setErrors({}); setRunning(true)
    scanProgress.begin(scanPlayers.length)
    let next = 0
    async function worker() {
      while (!abort.signal.aborted && next < scanPlayers.length) {
        const player = scanPlayers[next++]
        let requestFailed = false
        try {
          const result = await api.get<Result>(`/collectables/${endpoint}/${encodeURIComponent(player.prospect_id)}`, { season, ...(auctions ? { hours } : {}) }, { signal: abort.signal })
          requestFailed = !!result.review_summary?.unavailable
          if (!abort.signal.aborted) {
            setScanSession(prev => ({ season, results: { ...(prev.season === season ? prev.results : {}), [player.prospect_id]: result } }))
            setCachedIds(prev => { const next = new Set(prev); next.delete(player.prospect_id); return next })
          }
          void client.invalidateQueries({ queryKey: ["research", "prospects"] })
          void client.invalidateQueries({ queryKey })
          void client.invalidateQueries({ queryKey: ["collectables", "price-history", player.prospect_id] })
        } catch (error) {
          requestFailed = true
          if (!abort.signal.aborted) setErrors(prev => ({ ...prev, [player.prospect_id]: errorText(error) }))
        } finally { if (!abort.signal.aborted) scanProgress.step(requestFailed) }
      }
    }
    await Promise.all([worker(), worker(), worker()])
    if (controller.current === abort) { controller.current = null; setRunning(false); scanProgress.finish(abort.signal.aborted) }
  }
  const canRetry = players.some(p => errors[p.prospect_id] || results[p.prospect_id]?.review_summary.unavailable)
  const listingFilters = { cosmic, auctions, grade: gradeFilter, hours, now }
  const playerRows = players.map(player => ({
    player,
    displayPlayer: cosmic ? player : withGradeSource(player, gradeSource, pipeline.data?.rows[player.prospect_id]?.player),
    result: results[player.prospect_id],
    error: errors[player.prospect_id],
    auctionMedians: auctions && results[player.prospect_id] ? auctionSerialMedians(results[player.prospect_id].rows, listingFilters) : undefined,
    pricing: latestPricing(results[player.prospect_id]?.pricing, results[player.prospect_id]?.median_499, player.pricing, player.median_499),
  }))
  const scatterResults = auctions ? [] : playerRows.map(({ displayPlayer, pricing }) => ({ player: displayPlayer, pricing }))
  const tableRows = playerRows.filter(row => {
    if (!activeListingsOnly) return true
    return !!row.result && !row.error && filterQueryListings(row.result.rows, listingFilters)
      .some(listing => passesListingChecks(listing, row.player.Name, listingFilters))
  })
  type TableRow = typeof tableRows[number]
  const columns: QueryColumn<TableRow>[] = [
    { key: "rank", label: "Rank", numeric: true, value: row => row.displayPlayer.overall_rank },
    { key: "name", label: "Player", value: row => row.player.Name },
    { key: "team", label: "Team", value: row => row.player.Team },
    { key: "position", label: "Pos", value: row => row.player.Pos },
    ...(cosmic ? [{ key: "leaderboard", label: "Leaderboard", shortLabel: "Board", value: (row: TableRow) => row.player.leaderboard_kind === "pitching" ? "Pitching" : "Batting" }] : []),
    { key: "value", label: cosmic ? "WAR" : gradeSource === "pipeline" ? "MLB grade" : "FV", numeric: true,
      value: row => cosmic ? row.player.WAR : numericGrade(row.displayPlayer.FV),
      render: row => cosmic ? row.player.WAR?.toFixed(1) ?? "—" : row.displayPlayer.FV ?? "—" },
    ...(auctions ? auctionSerials.map((serial): QueryColumn<TableRow> => ({
      key: `price-${serial}`, label: `/${serial}`, numeric: true,
      title: `/${serial} median current bid in USD · current search only`,
      value: row => row.auctionMedians?.[serial]?.median,
      render: row => {
        const price = row.auctionMedians?.[serial]
        return <span title={price ? `${price.count} priced listings · Current search · USD, shipping and tax excluded` : row.error ? "Search failed; retry to populate" : "Search listings to populate"}>{money(price?.median ?? null)}</span>
      },
    })) : buckets.map(({ value, label }): QueryColumn<TableRow> => ({
      key: `price-${value}`, label: `${cosmic ? "" : "/499 "}${label}`, shortLabel: label, numeric: true,
      title: `${label} median price in USD`, value: row => bucketPrice(row.pricing, value)?.median,
      render: row => <span title={bucketPrice(row.pricing, value) ? `${bucketPrice(row.pricing, value)?.count ?? 0} listings · ${date(row.pricing!.as_of)} · USD, shipping and tax excluded` : "Not scanned yet"}>{money(bucketPrice(row.pricing, value)?.median ?? null)}</span>,
    }))),
    ...(!cosmic ? SCOUTING_TOOLS.filter(([key]) => tableRows.some(row => row.displayPlayer[key] != null)).map(([key, label]): QueryColumn<TableRow> => ({
      key: `tool-${key}`, label: `${label} ${gradeSource === "pipeline" ? "Proj" : "P/F"}`, shortLabel: key, numeric: true,
      title: `Sort ${label.toLowerCase()} by ${gradeSource === "pipeline" ? "projected" : "future"} grade`,
      value: row => numericGrade(row.displayPlayer[key]), render: row => row.displayPlayer[key] ?? "—",
    })) : []),
  ]
  const playerControls = (<>
    <label className="grid min-w-36 flex-[1_1_10rem] gap-1 text-xs font-medium text-muted-foreground">Search players
      <span className="relative"><Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-muted-foreground" /><Input type="search" placeholder="Player name…" value={playerSearch} disabled={running} onChange={e => setPlayerSearch(e.target.value)} className="h-9 bg-background pl-8 text-sm text-foreground" /></span>
    </label>
    <label className="grid w-28 shrink-0 gap-1 text-xs font-medium text-muted-foreground">Players
      <select aria-label="Players" className="h-9 w-full rounded-md border bg-background px-2 text-sm text-foreground" value={excludePitchers ? "hitters" : "all"} disabled={running} onChange={event => setExcludePitchers(event.target.value === "hitters")}>
        <option value="all">All players</option><option value="hitters">Hitters only</option>
      </select>
    </label>
  </>)
  const listingControls = !cosmic && (
    <label className="grid w-32 shrink-0 gap-1 text-xs font-medium text-muted-foreground">Listing grade
      <select aria-label="Listing grade" className="h-9 w-full rounded-md border bg-background px-2 text-sm text-foreground" value={gradeFilter} onChange={event => setGradeFilter(event.target.value)}>
        <option value="all">All grades</option>{buckets.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
  )
  const resetFilters = (activeListingsOnly || playerSearch || !excludePitchers || gradeFilter !== "all") && <Button variant="ghost" size="sm" className="h-9" disabled={running} onClick={() => { setActiveListingsOnly(false); setPlayerSearch(""); setExcludePitchers(true); setGradeFilter("all") }}>Reset filters</Button>
  const scanControls = (<>
    <Button disabled={running || !players.length} onClick={() => void scan()}>Search listings</Button>{running && <Button variant="outline" onClick={() => { controller.current?.abort() }}>Stop</Button>}{canRetry && <Button variant="outline" disabled={running} onClick={() => void scan(true)}>Retry failed</Button>}
  </>)
  const scatterControl = (!auctions && <Dialog>
      <DialogTrigger asChild><Button variant="outline"><ChartScatter className="size-4" />Show scatter</Button></DialogTrigger>
      <DialogContent className="flex h-[96dvh] max-h-[96dvh] flex-col gap-2 overflow-y-auto p-3 sm:max-w-[96vw]">
        {!cosmic && gradeSource === "pipeline" && <GradeSourceStatus query={pipeline} />}
        <DialogHeader className="shrink-0 gap-1 pr-8">
          <DialogTitle>Query results — price scatter</DialogTitle>
          <DialogDescription className="sr-only">{cosmic ? "Cosmic Chrome Rookie RC Ref WAR B100+P25" : auctions ? `Auctions - Prospect 1st Bowman Refractor Auto · ${hours === 0 ? "No ending-time limit" : `Ending within ${hours} hours`}` : "Listings - Prospect 1st Bowman Refractor Auto"}. Filters are shared with the query results page.</DialogDescription>
        </DialogHeader>
        <QueryToolbar>{playerControls}{listingControls}{!cosmic && <GradeSourceSelect />}{resetFilters}{scanControls}<QueryScanProgress progress={scanProgress.progress} /></QueryToolbar>
        <QueryMethodology items={queryDescription({ queryId, hours, grade: gradeFilter, excludePitchers, playerSearch, activeOnly: activeListingsOnly, gradeSource }).map(item => <><strong>{item.label}: </strong>{item.text}</>)} />
        {board.isPending ? <p role="status">Loading saved medians…</p> : board.isError ? <p role="alert">{errorText(board.error)} <Button variant="outline" onClick={() => void board.refetch()}>Retry saved medians</Button></p> : <>
          <ProspectPriceScatter results={scatterResults} queryId={queryId} grade={gradeFilter} hours={hours} season={board.data?.season ?? new Date().getFullYear()} />
        </>}
      </DialogContent>
    </Dialog>)
  const methodology = queryDescription({ queryId, hours, grade: gradeFilter, excludePitchers, playerSearch, activeOnly: activeListingsOnly, gradeSource }).map(item => <><strong>{item.label}: </strong>{item.text}</>)
  return <section className="space-y-3">
    <QueryMethodology items={methodology}>
      {board.data && <ul className="list-disc space-y-1 pb-2 pl-4"><li><a className="text-primary underline" href={board.data.source_url} target="_blank" rel="noreferrer">{board.data.season} FanGraphs board</a>{cosmic && <> · Minimum {board.data.min_pa ?? 0} PA / {board.data.min_ip ?? 0} IP</>}</li>
      {!auctions && !cosmic && <li><Link className="text-primary underline" to="/research/prospects/rankings">Saved medians in prospect rankings</Link></li>}</ul>}
      {!cosmic && gradeSource === "pipeline" && <GradeSourceStatus query={pipeline} />}
    </QueryMethodology>
    <QueryToolbar>
      {queryControls}{playerControls}{listingControls}{!cosmic && <GradeSourceSelect />}
      <Button variant={activeListingsOnly ? "default" : "outline"} aria-pressed={activeListingsOnly} title="Show only players with a scanned listing that passes every card check" onClick={() => setActiveListingsOnly(value => !value)}>Active results only</Button>
      {scanControls}{scatterControl}{resetFilters}
      <QueryScanProgress progress={scanProgress.progress} />
    </QueryToolbar>
    {board.isPending && <p role="status">Loading players…</p>}
    {board.isError && <p role="alert">{errorText(board.error)} <Button variant="outline" onClick={() => void board.refetch()}>Retry rankings</Button></p>}
    {!cacheAvailable && <p role="status" className="text-xs text-muted-foreground">Results loaded, but browser storage could not save them. Reloading may lose these results.</p>}
    {board.data && tableRows.length === 0 && <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">{activeListingsOnly ? "No listings pass every check. Run a scan or turn off Active results only to see all players." : "No prospects match these filters. Try another name or include pitchers."}</div>}
    <QueryResultsTable rows={tableRows} columns={columns} getId={row => row.player.prospect_id} getName={row => row.player.Name} getPlayerHref={row => playerProfileHref(row.player.prospect_id, !cosmic, board.data?.season)} renderExpanded={({ player, displayPlayer, result, error }) => {
      const visibleRows = filterQueryListings(result?.rows ?? [], listingFilters)
      if (auctions) visibleRows.sort((a, b) => Date.parse(a.end_time!) - Date.parse(b.end_time!))
      return (
        <div className="space-y-4 border-t p-4">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <Link className="inline-flex items-center gap-1 font-semibold text-primary hover:underline" to={cosmic ? `/research/players/${encodeURIComponent(player.prospect_id)}` : `/research/prospects/players/${encodeURIComponent(player.prospect_id)}?season=${board.data!.season}`} target="_blank" rel="noopener noreferrer" title="Open player page in a new tab">
              {player.Name}<ExternalLink className="size-3.5" aria-hidden="true" />
            </Link>
            <span className="text-muted-foreground">{player.Team}{player.Pos ? ` · ${player.Pos}` : ""}{displayPlayer.org_rank != null ? ` · Organization #${displayPlayer.org_rank}` : ""}</span>
            {!cosmic && <PlayerReport player={player} season={board.data!.season} boardUrl={board.data!.source_url} />}
          </div>
          {!auctions && <ProspectPriceHistory id={player.prospect_id} name={player.Name} queryId={queryId} hours={hours} />}
          {error && <p role="alert" className="text-destructive">{error}</p>}
          {!result && <p className="text-sm text-muted-foreground">Run the scan to load current listings.{!auctions && " Saved medians above reflect the last successful scan."}</p>}
          {result?.possibly_truncated && <p className="text-sm">eBay’s result limit was reached; additional listings may exist. {!auctions && "The median uses retrieved listings."}</p>}
          {result && <div className="flex flex-wrap justify-between gap-2 text-xs text-muted-foreground"><p>{cachedIds.has(player.prospect_id) ? "Cached · Last scanned" : "Scanned"} {new Date(result.fetched_at).toLocaleString()}{!cosmic && <> · Expected 1st Bowman year: {result.expected_year ?? "Not yet sourced"}</>}</p></div>}
          {result && !visibleRows.length && <p className="py-6 text-center text-sm text-muted-foreground">{"No listings match the current filters. Try changing the listing filter, or run a new scan."}</p>}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{visibleRows.map(row => <CardTile key={row.item_id} row={row} playerName={player.Name} filters={listingFilters} />)}</div>
        </div>
      )
    }} />
  </section>
}


function date(value: string) {
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })
}

function PlayerReport({ player, season, boardUrl }: { player: Player; season: number; boardUrl: string }) {
  const sourceUrl = player.source_path?.startsWith("/players/")
    ? `https://www.fangraphs.com${player.source_path}` : boardUrl
  return <ProspectReportDialog id={player.prospect_id} name={player.Name} season={season} sourceUrl={sourceUrl} report={player.scouting_report}>
    <dl className="flex flex-wrap gap-6 text-sm">
      <div><dt className="text-muted-foreground">FanGraphs FV</dt><dd className="font-semibold">{player.FV ?? "—"}</dd></div>
      <div><dt className="text-muted-foreground">Overall rank</dt><dd className="font-semibold">{player.overall_rank != null ? `#${player.overall_rank}` : "Unranked"}</dd></div>
      <div><dt className="text-muted-foreground">Organization rank</dt><dd className="font-semibold">{player.org_rank != null ? `#${player.org_rank}` : "Unranked"}</dd></div>
    </dl>
    <ScoutingBreakdown player={player} />
  </ProspectReportDialog>
}

function ScoutingBreakdown({ player, compact = false, source = "fangraphs" }: { player: Player; compact?: boolean; source?: GradeSource }) {
  const tools = SCOUTING_TOOLS.filter(([key]) => player[key] != null && String(player[key]).trim() !== "")
  if (compact) return <span className="flex shrink-0 items-center gap-2 border-l pl-2 text-xs" aria-label={`${player.Name} present and future scouting grades`}>
    <span className="text-muted-foreground" title={source === "pipeline" ? "MLB Pipeline projected grades" : "FanGraphs present / future grades"}>{source === "pipeline" ? "MLB Proj" : "FG P/F"}</span>
    {tools.length ? tools.map(([key, label]) => <span key={key} className="whitespace-nowrap" title={`${label} — ${source === "pipeline" ? "Projected" : "Present / Future"}`}>
      <span className="text-muted-foreground">{key}</span> <strong className="font-semibold tabular-nums">{String(player[key])}</strong>
    </span>) : <span className="text-muted-foreground">No category grades published</span>}
  </span>
  return <section aria-label={`${player.Name} scouting grades`} className="space-y-2">
    <h4 className="text-sm font-semibold">{source === "pipeline" ? "MLB Pipeline" : "FanGraphs"} scouting categories <span className="font-normal text-muted-foreground">· {source === "pipeline" ? "Projected" : "Present / Future"}</span></h4>
    {tools.length ? <dl className="flex flex-wrap gap-2">
      {tools.map(([key, label]) => <div key={key} className="rounded-md bg-muted/40 px-3 py-2">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="mt-0.5 text-sm font-semibold tabular-nums">{String(player[key])}</dd>
      </div>)}
    </dl> : <p className="text-xs text-muted-foreground">No category grades published.</p>}
    <p className="text-xs text-muted-foreground">{source === "pipeline" ? "MLB Pipeline publishes projected tool grades, without a current/future split." : "FanGraphs tool grades accompany the overall FV assessment; FV is not an average of these grades."}</p>
  </section>
}
