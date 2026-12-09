import { PlayerProfileLink, playerProfileHref } from "./PlayerProfileLink"
import { QueryMethodology, QueryToolbar, QueryScanProgress, useScanProgress } from "./QueryUi"
import { money } from "./priceFormatting"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { useQueries, useQuery } from "@tanstack/react-query"
import { Link } from "react-router"
import { api, errorText } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { QueryResultsTable, numericGrade, type QueryColumn } from "./QueryResultsTable"
import { useWatchlists } from "./watchlistsApi"
import { readQuerySession, writeQuerySession } from "./querySessionCache"
import { CardTile } from "./CardTile"
import { hasAutograph, passesListingChecks, reviewedListing } from "./listingChecks"
import { mlbAuctionSerials, auctionSerialMedians, type ListingFilters } from "./queryScatterData"
import type { ReviewedListing } from "./ProspectCards"
import type { Player } from "./ProspectCards"

type Card = ReviewedListing
type Scan = { rows: Card[]; fetched_at: string; possibly_truncated: boolean }
const validScan = (value: unknown): value is Scan => {
  const scan = value as Scan | null
  return !!scan && Array.isArray(scan.rows) && scan.rows.every(row => typeof row.item_id === "string" && typeof row.title === "string") && Number.isFinite(Date.parse(scan.fetched_at))
}
const grades = [{ value: "raw", label: "Raw" }, { value: "psa9", label: "PSA 9" }, { value: "psa10", label: "PSA 10" }]
const tools = ["Hit", "Game", "Raw", "Spd", "Fld", "Arm", "FB", "SL", "CB", "CH", "CMD"] as const
function median(rows: Card[], grade: string) {
  const values = rows.filter(row => row.price_grade === grade && row.currency === "USD" && row.price != null && Number.isFinite(row.price) && row.price > 0).map(row => row.price!).sort((a, b) => a - b)
  const mid = Math.floor(values.length / 2)
  return values.length ? values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2 : null
}

export default function PlayerCardQueries({ auctions, hours, queryControls, bowman = false }: { bowman?: boolean; auctions: boolean; hours: number; queryControls: ReactNode }) {
  const lists = useWatchlists()
  const [listId, setListId] = useState("all")
  const [search, setSearch] = useState("")
  const [grade, setGrade] = useState("all")
  const [activeOnly, setActiveOnly] = useState(false)
  const scanProgress = useScanProgress()
  const [running, setRunning] = useState(false)
  const [cacheAvailable, setCacheAvailable] = useState(true)
  const stopped = useRef(false)
  const [now, setNow] = useState(Date.now)
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => { clearInterval(timer); stopped.current = true } }, [])
  const endpoint = auctions ? bowman ? "bowman-war-auctions" : "topps-auctions" : "player-watchlist"
  const board = useQuery({ queryKey: ["collectables", endpoint, listId], queryFn: ({ signal }) => api.get<{ rows: Player[]; season?: number; min_pa?: number; min_ip?: number }>(`/collectables/${endpoint}`, auctions ? undefined : { list_id: listId }, { signal }) })
  const players = board.data?.rows ?? []
  const scans = useQueries({ queries: players.map(player => {
    const key = ["player-card-query-v1", endpoint, auctions ? board.data?.season : listId, player.prospect_id, auctions ? hours : 0]
    return {
      queryKey: key, enabled: false, retry: false, staleTime: Infinity,
      initialData: () => readQuerySession(key, validScan)?.data,
      queryFn: async ({ signal }: { signal: AbortSignal }) => {
        const result = await api.get<Scan>(`/collectables/${endpoint}/${encodeURIComponent(player.prospect_id)}`, auctions ? { season: board.data?.season, hours } : { list_id: listId }, { signal })
        setCacheAvailable(await writeQuerySession(key, result))
        return result
      },
    }
  }) })
  const listingFilters: ListingFilters = { profile: auctions ? bowman ? "bowman-war" : "topps" : "player-watchlist", cosmic: false, auctions, grade, hours, now }
  const serials = mlbAuctionSerials
  const allRows = players.map((player, index) => {
    const scan = scans[index]
    const cards = (scan.data?.rows ?? []).filter(card => {
      if (auctions && (!hasAutograph(card.title) || !mlbAuctionSerials.some(serial => serial === card.serial))) return false
      if (grade !== "all" && card.price_grade !== grade) return false
      const end = Date.parse(card.end_time ?? "")
      if (auctions) return card.format === "auction" && end > now && (hours === 0 || end - now < hours * 3600000)
      return card.end_time ? end > now : card.format !== "auction"
    })
    return { player, scan, cards, auctionMedians: auctions ? auctionSerialMedians(cards, listingFilters, serials) : undefined }
  }).filter(({ player }) => search.toLowerCase().trim().split(/\s+/).every(word => player.Name.toLowerCase().includes(word)))
  const rows = allRows.filter(row => !activeOnly || row.cards.some(card => passesListingChecks(reviewedListing(card), row.player.Name, listingFilters)))
  type Row = typeof rows[number]
  const columns: QueryColumn<Row>[] = [
    { key: "rank", label: "Rank", numeric: true, value: row => row.player.overall_rank },
    { key: "name", label: "Player", value: row => row.player.Name },
    { key: "team", label: "Team", value: row => row.player.Team },
    { key: "position", label: "Pos", value: row => row.player.Pos },
    ...(auctions ? [{ key: "board", label: "Board", value: (row: Row) => row.player.leaderboard_kind === "pitching" ? "Pitching" : "Batting" }] : []),
    { key: "value", label: auctions ? "WAR" : "FV", numeric: true, value: row => auctions ? row.player.WAR : numericGrade(row.player.FV), render: row => auctions ? row.player.WAR?.toFixed(1) ?? "—" : row.player.FV ?? "—" },
    ...(auctions ? serials.map((serial): QueryColumn<Row> => ({
      key: `price-${serial}`, label: `/${serial}`, numeric: true,
      title: `/${serial} median current bid in USD · selected grade and auction window · shipping and tax excluded`,
      value: row => row.auctionMedians?.[serial]?.median,
      render: row => <span title={`${row.auctionMedians?.[serial]?.count ?? 0} priced listings · Current search · USD, shipping and tax excluded`}>{money(row.auctionMedians?.[serial]?.median)}</span>,
    })) : grades.map(({ value, label }): QueryColumn<Row> => ({ key: `price-${value}`, label, numeric: true, title: `${label} median USD ${auctions ? "current bid" : "asking price / current bid"}; all matched card types combined, shipping and tax excluded`, value: row => median(row.cards, value), render: row => money(median(row.cards, value)) }))),
    ...(!auctions ? tools.filter(tool => players.some(player => player[tool] != null)).map((tool): QueryColumn<Row> => ({ key: tool, label: tool, numeric: true, value: row => numericGrade(row.player[tool]), render: row => row.player[tool] ?? "—" })) : []),
    { key: "listings", label: "Listings", numeric: true, value: row => row.scan.data ? row.cards.length : null },
    { key: "status", label: "Status", value: row => row.scan.isFetching ? "Searching…" : row.scan.isError ? "Retry needed" : row.scan.data ? "Scanned" : "Not scanned" },
  ]
  async function scanAll(selectedRows = allRows) {
    stopped.current = false
    setRunning(true)
    scanProgress.begin(selectedRows.length)
    try {
      for (const row of selectedRows) {
        if (stopped.current) break
        const result = await row.scan.refetch()
        scanProgress.step(result.isError)
      }
    } finally { setRunning(false); scanProgress.finish(stopped.current) }
  }
  const methodology = [
    auctions ? `Top 200 batters and top 75 pitchers by ${board.data?.season ?? "season"} WAR; no minimum PA or IP. Two-way players appear once.` : "Players on the selected watchlist, deduplicated by player. All watched players combines lists.",
    auctions ? bowman ? "Titles must match the player, 1st/first Bowman, auto/autograph and a numbered refractor, xfractor or superfractor. Lots, replicas, non-autos and in-person autographs are excluded." : "Titles must match the player, Topps, rookie/RC, auto/autograph and a numbered refractor, xfractor or superfractor. Lots, in-person autographs, non-autos, rookie-cup and explicit non-rookie/non-refractor titles are excluded." : "All brands, years and card types; no rookie, autograph or refractor requirement. Names match listing titles; namesakes cannot be distinguished automatically.",
    auctions ? `Auctions only ${hours ? `ending within ${hours} hours` : "with no ending-time limit"}. Grade filters apply to listings and table medians. All grades includes raw and other slab grades.` : "Auctions and Buy It Now; ended auctions are excluded. The grade filter applies to displayed listings.",
    auctions ? bowman ? "Bowman years use sourced card-year references. Missing evidence is a yellow warning and does not hide otherwise-matching active cards. Confirmed year conflicts are excluded; title wording does not independently verify the year." : "Rookie checks use sourced card years or confirmed RC-logo evidence. Unconfirmed year +1 is yellow; other unknown or conflicting years fail the check. Title RC wording alone is not logo confirmation." : "Selected-grade, player, positive USD price and active-listing checks determine eligibility for Active results only.",
    auctions ? `Active results only keeps players with at least one matching live listing that passes the selected filters and card checks${bowman ? "; a missing year reference is allowed as a warning" : "; unverified rookie years do not pass"}.` : "Active results only hides players without a scanned listing passing all applicable checks.",
    auctions ? "Print-run columns show median current USD bids, combining grades when All grades is selected. Only /499, /299, /250, /199, /99, /75, /50, /25, /10, /5 and /1 are included, in that order. Shipping and tax are excluded; these are not completed-sale fair values. Dollars display rounded; calculations retain precision." : "Raw / PSA 9 / PSA 10 columns show median current USD prices across matched card types, excluding shipping and tax. They are not like-for-like fair values.",
    "Search listings processes the current player selection; progress counts completed requests, including failures. US-located baseball cards, up to 10,000 listings per player. Results are cached in this browser; search again to refresh. No median history is saved.",
  ]
  return <div className="space-y-4">
    <QueryMethodology items={methodology}>{!auctions && <Link className="inline-block pb-2 text-primary underline" to="/collectables/watchlist">Manage watched players</Link>}</QueryMethodology>
    <QueryToolbar>
      {queryControls}
      {!auctions && <label className="grid gap-1 text-xs">Watchlist<select aria-label="Watchlist" disabled={running} className="h-9 rounded-md border bg-background px-2" value={listId} onChange={event => setListId(event.target.value)}><option value="all">All watched players</option>{lists.data?.rows.map(list => <option key={list.id} value={list.id}>{list.name}</option>)}</select></label>}
      <label className="grid gap-1 text-xs">Player<Input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search players…" /></label>
      <label className="grid gap-1 text-xs">Grade<select aria-label="Grade" className="h-9 rounded-md border bg-background px-2" value={grade} onChange={event => setGrade(event.target.value)}><option value="all">All grades</option>{grades.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
      <Button variant={activeOnly ? "default" : "outline"} aria-pressed={activeOnly} title={bowman ? "Show players with active matching listings; an unavailable year reference is a warning, not a mismatch" : "Show only players with active listings that pass all matching checks and the selected filters"} onClick={() => setActiveOnly(value => !value)}>Active results only</Button>
      <Button disabled={running || !allRows.length} onClick={() => void scanAll()}>Search listings</Button>
      {running && <Button variant="outline" title="Stop after the current player finishes" onClick={() => { stopped.current = true }}>Stop</Button>}
      <QueryScanProgress progress={scanProgress.progress} />
    </QueryToolbar>
    {board.isPending && <p role="status">Loading players…</p>}
    {board.isError && <p role="alert">{errorText(board.error)}</p>}
    {!auctions && lists.isError && <p role="alert">{errorText(lists.error)}</p>}
    {!cacheAvailable && <p role="status">Results loaded, but browser storage could not save them. Reloading may lose these results.</p>}
    {board.data && !players.length && <p>No players on this watchlist. Add players in Manage watched players to search their cards.</p>}
    <QueryResultsTable rows={rows} columns={columns} getId={row => row.player.prospect_id} getName={row => row.player.Name} getPlayerHref={row => playerProfileHref(row.player.prospect_id, !auctions, row.player.season ?? board.data?.season)} renderExpanded={({ player, scan, cards }) => <div className="space-y-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="font-semibold"><PlayerProfileLink href={playerProfileHref(player.prospect_id, !auctions, player.season ?? board.data?.season)} name={player.Name} /></h3><Button variant="outline" disabled={running || scan.isFetching} onClick={() => void scanAll(allRows.filter(row => row.player.prospect_id === player.prospect_id))}>Search listings</Button></div>
      {scan.isError && <p role="alert" className="text-destructive">{errorText(scan.error)} Retry this player; any prior results remain visible.</p>}
      {scan.data && <p className="text-xs text-muted-foreground">Last scanned {new Date(scan.data.fetched_at).toLocaleString()}{scan.data.possibly_truncated && " · Result limit reached; more listings may be available on eBay."}</p>}
      {!cards.length && <p className="text-sm text-muted-foreground">{scan.data ? "No matching listings for these filters." : "Search this player or Search listings to load available cards."}</p>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{cards.map(card => <CardTile key={card.item_id} row={card} playerName={player.Name} filters={listingFilters} />)}</div>
    </div>} />
  </div>
}
