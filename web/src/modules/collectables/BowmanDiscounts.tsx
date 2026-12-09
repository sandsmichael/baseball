import { playerProfileHref } from "./PlayerProfileLink"
import { QueryMethodology, QueryToolbar, QueryScanProgress } from "./QueryUi"
import { money } from "./priceFormatting"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { useQuery } from "@tanstack/react-query"
import { api, errorText } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { rookieYearCheck } from "./listingChecks"
import { CardTile } from "./CardTile"
import type { Listing } from "./api"
import type { ReviewedListing } from "./ProspectCards"
import type { ListingFilters } from "./queryScatterData"
import { QueryResultsTable, type QueryColumn } from "./QueryResultsTable"

type Issue = { card_type?: "bowman-first" | "topps-rookie"; set_name?: string | null; parallel?: string; serial?: number; year: number | null; issue: string | null }
type Card = Listing & Issue & { price_observed_at?: string; card_review?: ReviewedListing["review"] | null; item_id: string; title: string; url: string; grade: number; end_time: string; delivered_price: number | null; comparison_price?: number | null; shipping_included?: boolean; fair_value: number | null; discount_pct: number | null; max_bid: number | null; source: string | null; comp_count: number; candidate: boolean }
type Value = Issue & { dataset?: "database" | "psa"; latest_sale?: string; oldest_sale?: string; grade: number; fair_value: number; price_p25?: number; price_p75?: number; source: string; count: number; comps: { item_id: string; title: string; url: string; comp_price: number; sold_at: string; marketplace?: string; source?: string; first_card_verified?: boolean }[] }
type Scan = { rows: Card[]; valuations: Value[]; fetched_at: string; possibly_truncated: boolean; search_errors?: string[] }
type Collection = { jobs: Record<string, { status?: string; error?: string; finished_at?: string; heartbeat?: string; completed?: number; total?: number }>; sales: Record<string, number>; psa_sources: { spec_id: string; url: string; status: string; error?: string; checked_at?: string }[] }
type Player = { prospect_id: string; Name: string; WAR: number; leaderboard_kind: string; overall_rank: number; scan: Scan | null }
const sameIssue = (a: Issue, b: Issue) => (a.serial ?? 499) === (b.serial ?? 499) && a.year === b.year && a.issue === b.issue && (a.card_type ?? "bowman-first") === (b.card_type ?? "bowman-first") && (a.set_name ?? "Bowman Chrome 1st") === (b.set_name ?? "Bowman Chrome 1st") && (a.parallel ?? "refractor") === (b.parallel ?? "refractor")
const clipped = (value: string) => <span className="block truncate" title={value}>{value}</span>

export default function BowmanDiscounts({ hours, queryControls }: { hours: number; queryControls: ReactNode }) {
  const [saleDays, setSaleDays] = useState("90")
  const [lastSales, setLastSales] = useState("0")
  const valueBasis = "database"
  const saleParams = `sale_days=${saleDays}&last_sales=${lastSales}&value_basis=${valueBasis}`
  const board = useQuery({ queryKey: ["bowman-discounts", hours, saleDays, lastSales, valueBasis], queryFn: () => api.get<{ season: number; rows: Player[]; collection?: Collection }>("/collectables/bowman-discounts", { hours, sale_days: Number(saleDays), last_sales: Number(lastSales), value_basis: valueBasis }), refetchInterval: 10000 })
  const [scans, setScans] = useState<Record<string, Scan>>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [running, setRunning] = useState<string | null>(null)
  const [progress, setProgress] = useState<{ completed: number; total: number; failed: number; status: "Scanning" | "Complete" | "Stopped" } | null>(null)
  const [confirming, setConfirming] = useState<string | null>(null)
  const [serial, setSerial] = useState("all")
  const [search, setSearch] = useState("")
  const [discountsOnly, setDiscountsOnly] = useState(true)
  const [matchingOnly, setMatchingOnly] = useState(false)
  const [now, setNow] = useState(Date.now)
  const stop = useRef(false)
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 10000); return () => { stop.current = true; clearInterval(timer) } }, [])
  useEffect(() => { setScans({}) }, [saleDays, lastSales, valueBasis, board.dataUpdatedAt])
  const datasets = ["database"] as const
  const players = (board.data?.rows ?? []).filter(p => p.Name.toLowerCase().includes(search.toLowerCase()))
  const rows = players.map(player => {
    const scan = scans[player.prospect_id] ?? player.scan
    const cards = (scan?.rows ?? []).filter(c => Date.parse(c.end_time) > now && (!hours || Date.parse(c.end_time) - now < hours * 3600000) && (serial === "all" || c.serial === Number(serial)) && [9, 10].includes(c.grade) && (!discountsOnly || c.candidate))
    return { ...player, scan, cards }
  }).filter(row => !matchingOnly || row.cards.length > 0)
  type Row = typeof rows[number]
  async function run(selected: Player[], refresh: boolean) {
    stop.current = false
    let completed = 0, failed = 0
    setProgress({ completed, total: selected.length, failed, status: "Scanning" })
    try {
      for (const player of selected) {
        if (stop.current) break
        setRunning(player.prospect_id)
        try {
          const result = await api.post<Scan>(`/collectables/bowman-discounts/${player.prospect_id}/scan?season=${board.data?.season}&hours=${hours}&refresh=${refresh}&${saleParams}`)
          setScans(previous => ({ ...previous, [player.prospect_id]: result }))
          setErrors(previous => ({ ...previous, [player.prospect_id]: "" }))
          if (result.search_errors?.length) failed++
        } catch (error) { failed++; setErrors(previous => ({ ...previous, [player.prospect_id]: errorText(error) })) }
        completed++
        setProgress({ completed, total: selected.length, failed, status: "Scanning" })
      }
    } finally {
      setRunning(null)
      setProgress({ completed, total: selected.length, failed, status: completed === selected.length ? "Complete" : "Stopped" })
    }
  }
  async function confirmLogo(player: Player, card: Card, confirmed: boolean) {
    setConfirming(card.item_id)
    try {
      const scan = await api.post<Scan>(`/collectables/bowman-discounts/${player.prospect_id}/rc-logo?season=${board.data?.season}&hours=${hours}&${saleParams}`, { item_id: card.item_id, image_url: card.image_url, confirmed })
      setScans(previous => ({ ...previous, [player.prospect_id]: scan }))
      setErrors(previous => ({ ...previous, [player.prospect_id]: "" }))
    } catch (error) { setErrors(previous => ({ ...previous, [player.prospect_id]: errorText(error) })) }
    finally { setConfirming(null) }
  }
  const columns: QueryColumn<Row>[] = [
    { key: "name", label: "Player", value: r => r.Name, render: r => clipped(r.Name) },
    { key: "board", label: "Board", value: r => r.leaderboard_kind, render: r => clipped(r.leaderboard_kind === "pitching" ? "Pitching" : "Batting") },
    { key: "rank", label: "WAR rank", numeric: true, value: r => r.overall_rank, render: r => clipped(String(r.overall_rank)) },
    { key: "war", label: "WAR", numeric: true, value: r => r.WAR, render: r => clipped(r.WAR.toFixed(1)) },
    ...[10, 9].flatMap(psa => [499, 299, 250].map(variation => ({
      key: `psa${psa}-${variation}`, group: `PSA ${psa}`, label: `/${variation}`, numeric: true,
      title: `PSA ${psa} /${variation} auctions matching the selected filters`,
      value: (r: Row) => r.scan ? r.cards.filter(c => c.grade === psa && c.serial === variation).length : null,
    }))),
    { key: "candidates", label: "Auctions", numeric: true, value: r => r.scan ? r.cards.length : null },
    { key: "discount", label: "Best discount", numeric: true, title: "Current bid plus available shipping versus same-year, issue and grade estimate; unknown shipping and tax excluded", value: r => r.cards.some(c => c.discount_pct != null) ? Math.max(...r.cards.flatMap(c => c.discount_pct == null ? [] : [c.discount_pct])) : null, render: r => { const values = r.cards.flatMap(c => c.discount_pct == null ? [] : [c.discount_pct]); return values.length ? clipped(`${Math.max(...values).toFixed(1)}%`) : "—" } },
    { key: "status", label: "Status", value: r => running === r.prospect_id ? "Scanning…" : errors[r.prospect_id] ? "Retry needed" : r.scan ? r.scan.valuations.length ? "Saved" : "No sales" : "Not scanned", render: r => clipped(running === r.prospect_id ? "Scanning…" : errors[r.prospect_id] ? "Retry needed" : r.scan ? r.scan.valuations.length ? "Saved" : "No sales" : "Not scanned") },
  ]
  const listingFilters: ListingFilters = { profile: "bowman-discounts", cosmic: false, auctions: true, grade: "all", hours, now }
  function listingReview(card: Card, scan: Scan | null): ReviewedListing {
    const references = scan?.valuations.filter(value => sameIssue(value, card) && value.source === "sold" && (value.dataset ?? "database") === valueBasis) ?? []
    const comparable = references.find(value => value.grade === card.grade)
    const sales = comparable?.comps.filter(comp => comp.comp_price > 0 && Number.isFinite(Date.parse(comp.sold_at)) && Date.parse(comp.sold_at) <= now) ?? []
    const topps = card.card_type === "topps-rookie"
    const sourced = topps ? card.card_review?.year_verified === true && card.card_review.expected_year === card.year : references.some(value => value.comps.length > 0)
    const expectedYear = topps ? card.card_review?.expected_year ?? null : sourced ? card.year : null
    const sources = topps ? card.card_review?.sources ?? [] : [...new Set(references.flatMap(value => value.comps.map(comp => comp.url)))]
    const title = card.title.toLowerCase()
    return { ...card, serial: card.serial, is_499: card.serial === 499, price_grade: card.grade === 10 ? "psa10" : card.grade === 9 ? "psa9" : null,
      review: { evidence: card.card_review?.evidence ?? [], sources,
        method: "Listing identity and historical completed-sale comparisons", expected_year: expectedYear,
        listing_year: card.year, year_verified: sourced,
        checks: [
          ...(topps ? [
            { label: "Topps", passed: /\btopps\b/i.test(title) },
            { label: "Rookie / RC", passed: /\b(rc|rookie)\b/i.test(title) && !/\b(non|not|no)\s*(rc|rookie)\b|\brookie cup\b/i.test(title) },
          ] : [{ label: "1st Bowman", passed: /\bbowman\b/i.test(title) && (/\b(1st|first)\b/i.test(title) || references.some(v => v.comps.some(comp => comp.first_card_verified !== false))), detail: sourced ? "Matched historical Bowman issue" : "Based on listing title" }]),
          { label: "Autograph", passed: /\b(autos?|autographs?|autographed)\b/i.test(title) && !/\b(no|non|not|without)(?: an?)? (autos?|autographs?|autographed)\b|\bnonauto\b|\bin person\b/i.test(title) },
          { label: `Serial /${card.serial}`, passed: [250, 299, 499].includes(card.serial ?? 0), detail: `${card.parallel ?? "Unspecified parallel"}; comps must match this print run and parallel` },
          { label: `PSA ${card.grade}`, passed: [9, 10].includes(card.grade), detail: "PSA card grade; autograph grades are not card grades" },
          ...(topps ? [rookieYearCheck(card.card_review ?? { evidence: [], sources: [], method: "Unreviewed", year_verified: false, expected_year: null, listing_year: card.year })] : [{ label: "Year match", passed: sourced, detail: expectedYear == null ? "Expected card year not independently sourced" : `Expected ${expectedYear}; listing ${card.year ?? "unknown"}` }]),
          { label: "Historical sales", passed: card.source === "sold" && sales.length > 0, detail: `${sales.length} dated sales of this issue and PSA grade; asking prices excluded` },
          { label: "Below fair value", passed: card.source === "sold" && sales.length > 0 && card.candidate && card.fair_value != null, detail: card.shipping_included === false ? "Current bid versus historical sales; unknown shipping and tax excluded" : "Current bid plus shipping versus historical sales; tax excluded" },
        ] },
    }
  }
  const methodology = [
    `Top 200 batters and top 75 pitchers by ${board.data?.season ?? "season"} FanGraphs WAR, with no playing-time minimum; two-way players appear once.`,
    "Auctions only: 1st Bowman or Topps rookie/RC autographs numbered /499, /299 or /250, PSA 10 or PSA 9. Lots, replicas, in-person autos and ambiguous grades are excluded. Ending within limits live auctions, not historical sales.",
    "Bowman identity uses title wording or a verified matching historical issue. Topps year checks pass on a sourced rookie-card year or an RC logo confirmed on the listing image. Unconfirmed year +1 is yellow; other unknown/conflicting years remain red. Seller RC text is not logo verification.",
    "Fair values use only confirmed sales from our eBay workflow, separately by player, family, set, year, card number, parallel, print run and PSA grade. Asking prices, third-party imports and unconfirmed closing bids are excluded. Missing or ambiguous identity stays unvalued; one unique historical issue may supply a missing card number.",
    "Sales window selects all dates or the last 30/90 days. Sale count then selects all matching sales or the latest 5/10/15. Median, P25 and P75 use that same sample; percentiles use linear interpolation. Sparse samples may be unreliable; inspect sale dates and links.",
    "Discounts only requires the current bid, plus shipping when known, to be below the median. Unknown shipping does not exclude a listing; tax is excluded. The bid ceiling subtracts known shipping and $0.01. Displayed dollars are rounded; calculations retain precision. Active results only hides players without cards matching the selected filters.",
    "Search listings refreshes the selected players; progress counts completed player requests, including failures. US listings; up to 10,000 auctions per card family and 200 accessible sales per manual player search. Provider access limits can leave fair values blank.",
    "Scheduled discovery runs every 12 hours. Tracked auctions target checks 60/30/10 seconds before ending and checks after close; delays or undiscovered auctions can miss the final price. Daily imports and nightly backfill retain verified sales. A final bid is never proof of a sale.",
  ]
  return <div className="space-y-3">
    <QueryMethodology items={methodology}>
    <details className="text-xs text-muted-foreground"><summary className="cursor-pointer">Collection</summary>
      <div className="space-y-1 py-2">
        {Object.entries(board.data?.collection?.jobs ?? {}).filter(([name]) => !name.startsWith("psa-file:")).map(([name, job]) => <div key={name} title={job.error}>{name.replaceAll("_", " ")} · {job.status ?? "pending"}{job.completed != null ? ` · ${job.completed}/${job.total}` : ""}{job.finished_at || job.heartbeat ? ` · ${new Date(job.finished_at ?? job.heartbeat!).toLocaleString()}` : ""}</div>)}
      </div>
    </details>
    </QueryMethodology>
    <QueryToolbar>
      {queryControls}
      <label className="grid gap-1 text-xs">Player<Input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search players…" /></label>
      <label className="grid gap-1 text-xs">Print run<select aria-label="Print run" className="h-9 rounded-md border bg-background px-2" value={serial} onChange={e => setSerial(e.target.value)}><option value="all">All print runs</option>{[499, 299, 250].map(n => <option key={n} value={n}>/{n}</option>)}</select></label>
      <label className="grid gap-1 text-xs">Sales window<select aria-label="Sales window" className="h-9 rounded-md border bg-background px-2" disabled={!!running || !!confirming} value={saleDays} onChange={e => setSaleDays(e.target.value)}><option value="0">All dates</option><option value="30">30 days</option><option value="90">90 days</option></select></label>
      <label className="grid gap-1 text-xs">Sale count<select aria-label="Sale count" className="h-9 rounded-md border bg-background px-2" disabled={!!running || !!confirming} value={lastSales} onChange={e => setLastSales(e.target.value)}><option value="0">All sales</option>{[5,10,15].map(n => <option key={n} value={n}>Last {n}</option>)}</select></label>
      <Button variant={discountsOnly ? "default" : "outline"} aria-pressed={discountsOnly} onClick={() => setDiscountsOnly(value => !value)}>Discounts only</Button>
      <Button variant={matchingOnly ? "default" : "outline"} aria-pressed={matchingOnly} title="Show only players with cards matching the current time, print-run and discount filters" onClick={() => setMatchingOnly(value => !value)}>Active results only</Button>
      <Button disabled={!!running || !players.length} onClick={() => void run(players, true)}>Search listings</Button>
      {running && <Button variant="outline" onClick={() => { stop.current = true }}>Stop</Button>}
      <QueryScanProgress progress={progress ?? (board.data?.collection?.jobs.discovery?.status === "running" ? { status: "Searching", completed: board.data.collection.jobs.discovery.completed ?? 0, total: board.data.collection.jobs.discovery.total ?? 0, failed: 0 } : null)} />
    </QueryToolbar>
    {board.isPending && <p role="status">Loading WAR rankings…</p>}
    {board.isError && <p role="alert">{errorText(board.error)}</p>}
    <QueryResultsTable rows={rows} columns={columns} getId={r => r.prospect_id} getName={r => r.Name} getPlayerHref={r => playerProfileHref(r.prospect_id)} renderExpanded={row => <div className="space-y-3 p-4">
      <div className="flex items-center gap-3"><Button variant="outline" disabled={!!running} onClick={() => void run([row], true)}>Search listings</Button><span className="text-xs text-muted-foreground">{row.scan ? `Scanned ${new Date(row.scan.fetched_at).toLocaleString()}` : "Not scanned"}</span></div>
      {errors[row.prospect_id] && <p role="alert">{errors[row.prospect_id]}</p>}
      {row.scan?.search_errors?.map(message => <p key={message} role="alert" className="text-xs text-destructive">{message}</p>)}
      {row.scan?.possibly_truncated && <p role="status">Search limit reached; coverage is incomplete.</p>}
      {!row.cards.length && <p className="text-xs text-muted-foreground">No auctions matching these filters.</p>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{row.cards.map(card => {
        const values = row.scan?.valuations.filter(v => sameIssue(v, card) && v.grade === card.grade) ?? []
        return <CardTile key={card.item_id} row={listingReview(card, row.scan)} playerName={row.Name} filters={listingFilters} gradeLabel={`PSA ${card.grade}`} priceComparison={
          <div aria-label="Historical fair values" className="w-32 space-y-3 border-l pl-3 text-right tabular-nums">
            {datasets.map(dataset => {
              const estimate = values.find(v => (v.dataset ?? "database") === dataset)
              return <dl key={dataset} aria-label={`${"Database"} fair values`} title={estimate ? `${estimate.count} completed sales · ${new Date(estimate.oldest_sale ?? estimate.comps.at(-1)?.sold_at ?? "").toLocaleDateString()} – ${new Date(estimate.latest_sale ?? estimate.comps[0]?.sold_at ?? "").toLocaleDateString()}` : "No matching completed sales in this sample"}>
                <dt className="text-xs font-medium">{"eBay sales"}</dt>
                <dd className="text-[10px] text-muted-foreground">{estimate ? `${estimate.count} sales` : "No sales"}</dd>
                <div className="text-blue-700 dark:text-blue-400"><dt className="text-[11px]">Median</dt><dd className="text-xl font-semibold leading-tight tracking-tight">{money(estimate?.fair_value)}</dd></div>
                <div className="text-teal-700 dark:text-teal-400"><dt className="text-[11px]">25th percentile</dt><dd className="text-lg font-semibold leading-tight">{money(estimate?.price_p25)}</dd></div>
                <div className="text-violet-700 dark:text-violet-400"><dt className="text-[11px]">75th percentile</dt><dd className="text-lg font-semibold leading-tight">{money(estimate?.price_p75)}</dd></div>
              </dl>
            })}
          </div>
        }>
          {card.card_type === "topps-rookie" && <label className="flex items-center gap-2 text-xs text-muted-foreground" title="Confirm only after inspecting the RC logo on the listing image; title text and the Rookie Cup are not confirmation."><input type="checkbox" checked={card.card_review?.rc_logo_verified === true} disabled={!card.image_url || !!confirming || !!running} onChange={event => void confirmLogo(row, card, event.target.checked)} />RC logo confirmed</label>}
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs tabular-nums">
            <dt className="text-muted-foreground">Variation</dt><dd className="text-right">/{card.serial} · {card.parallel === "unspecified" ? "Parallel unverified" : card.parallel}</dd>
            <dt className="text-muted-foreground" title={card.shipping_included === false ? "Unknown shipping excluded from discount and bid ceiling" : undefined}>{card.shipping_included === false ? "Discount (excl. shipping)" : "Discount"}</dt><dd className="text-right">{card.discount_pct == null ? "—" : `${card.discount_pct.toFixed(1)}%`}</dd>
            <dt className="text-muted-foreground">Bid ceiling</dt><dd className="text-right" title="Fair value minus known shipping and $0.01; unknown shipping and tax excluded; not a guaranteed winning bid">{money(card.max_bid)}</dd>
          </dl>
          {datasets.map(dataset => {
            const estimate = values.find(v => (v.dataset ?? "database") === dataset)
            return <details key={dataset} className="text-xs text-muted-foreground"><summary className="cursor-pointer">{"Database"} sales ({estimate?.count ?? 0})</summary>
              <div className="space-y-1 py-2">{estimate?.comps.length ? estimate.comps.map(comp => <a key={comp.item_id} className="block truncate text-primary underline" title={comp.title} href={comp.url} target="_blank" rel="noreferrer">{new Date(comp.sold_at).toLocaleDateString()} · {money(comp.comp_price)} · {comp.marketplace ?? comp.source ?? "Source"}</a>) : "No matching historical sales."}</div>
            </details>
          })}
          {card.price_observed_at && <p className="text-xs text-muted-foreground">Price checked {new Date(card.price_observed_at).toLocaleTimeString()}</p>}
        </CardTile>
      })}</div>
      <details className="text-xs"><summary className="cursor-pointer">Market price database</summary><div className="space-y-1 py-2">{row.scan?.valuations.filter(v => [9, 10].includes(v.grade)).map((v, i) => <details key={i}><summary>{v.year ?? "Year unknown"} {v.set_name ?? "Bowman Chrome 1st"} {v.issue ?? "Card number unspecified"} · /{v.serial ?? 499} {v.parallel} · PSA {v.grade} · P25 {money(v.price_p25)} · Median {money(v.fair_value)} · P75 {money(v.price_p75)} · eBay sales · {v.count} comps</summary>{v.comps.map(c => <a key={c.item_id} className="block truncate text-primary underline" href={c.url} target="_blank" rel="noreferrer">{new Date(c.sold_at).toLocaleDateString()} · {money(c.comp_price)} · {c.marketplace ?? "eBay"} · {c.title}</a>)}</details>)}</div></details>
    </div>} />
  </div>
}
