import { QueryMethodology, QueryToolbar, QueryScanProgress, useScanProgress } from "./QueryUi"
import { passesListingChecks, reviewedListing } from "./listingChecks"
import { money } from "./priceFormatting"
import { useEffect, useState, type ReactNode } from "react"
import { useQueries } from "@tanstack/react-query"
import { Link } from "react-router"
import { readQuerySession, writeQuerySession } from "./querySessionCache"
import { CardTile } from "./CardTile"
import type { ReviewedListing } from "./ProspectCards"
import { QueryResultsTable, type QueryColumn } from "./QueryResultsTable"
import { Pencil, Trash2, Plus } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { api, errorText } from "@/lib/api"
import type { Listing } from "./api"
import type { ColumnDef } from "@tanstack/react-table"
import { DataTable } from "@/components/data/DataTable"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"

type Estimate = { value: number | null; source: "sold" | "asking"; count: number; condition: string; estimated_at: string; note: string; status: string }
type Entry = { id: string; q: string; expected_value: number | null; condition: string; estimates?: Partial<Record<"live", Estimate>>; enabled: boolean }
type Match = Listing & Partial<ReviewedListing> & { delivered_price: number | null; discount_pct: number | null; deal: boolean; auction_candidate: boolean }
type Scan = { rows: Match[]; fetched_at: string; possibly_truncated: boolean }
function isScan(value: unknown): value is Scan {
  const scan = value as Scan | null
  return !!scan && Array.isArray(scan.rows) && scan.rows.every(row => row && typeof row.item_id === "string" && typeof row.title === "string") && Number.isFinite(Date.parse(scan.fetched_at))
}
const scanKey = (entry: Entry) => ["queue-scan", "live", entry.id, entry.q, entry.expected_value ?? entry.estimates?.live?.value, entry.condition]
// Retain the existing browser key so all saved queue entries become Cards targets
// without copying, duplicating, or discarding user data.
const key = "collectables-queue-v1"
const blank = { q: "", expected_value: "", condition: "query" }
const conditions = ["ungraded", ...Array.from({ length: 10 }, (_, i) => `PSA ${10 - i}`)]
function readCardTargets(): Entry[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(key) || "[]")
    return Array.isArray(saved) ? saved.filter((v): v is Entry => v && typeof v.id === "string" && typeof v.q === "string" && typeof v.enabled === "boolean" && (v.expected_value === null || typeof v.expected_value === "number")).map(({ id, q, expected_value, enabled, condition, estimates }) => ({ id, q, expected_value, enabled, condition: conditions.includes(condition) ? condition : "query", estimates })) : []
  } catch { return [] }
}
export default function CardTargets({ view = "manage", queryControls }: { view?: "manage" | "offerings"; queryControls?: ReactNode }) {
  const scanProgress = useScanProgress()
  const [activeOnly, setActiveOnly] = useState(false)
  const showOfferings = view === "offerings"
  const [entries, setEntries] = useState(readCardTargets)
  const [draft, setDraft] = useState(blank)
  const [editing, setEditing] = useState<string | null>(null)
  const [error, setError] = useState("")
  const [now, setNow] = useState(Date.now)
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer) }, [])
  const mode = "live" as const
  const [auto, setAuto] = useState(() => readQuerySession(["offerings-auto"], (value): value is boolean => typeof value === "boolean")?.data ?? true)
  const [cacheAvailable, setCacheAvailable] = useState(true)
  const [dealsOnly, setDealsOnly] = useState(false)
  const [selected, setSelected] = useState("")
  const [formOpen, setFormOpen] = useState(false)
  const active = entries.filter(e => e.enabled)
  const scans = useQueries({ queries: active.map(entry => ({
    queryKey: scanKey(entry),
    initialData: () => readQuerySession(scanKey(entry), isScan)?.data,
    initialDataUpdatedAt: () => readQuerySession(scanKey(entry), isScan)?.savedAt,
    queryFn: async () => scanProgress.track(async () => {
      const result = await api.post<Scan>("/collectables/queue/scan", { q: entry.q, expected_value: entry.expected_value ?? entry.estimates?.[mode]?.value, condition: entry.condition, mode })
      setCacheAvailable(await writeQuerySession(scanKey(entry), result))
      return result
    }),
    enabled: showOfferings, retry: false, staleTime: Infinity, refetchOnMount: false, refetchOnReconnect: false, refetchOnWindowFocus: false,
    refetchInterval: showOfferings && auto ? 300_000 : false as const,
  })) })
  const valuations = useQueries({ queries: active.map(entry => ({
    queryKey: ["queue-value", mode, entry.id, entry.q, entry.condition],
    initialData: entry.estimates?.[mode],
    initialDataUpdatedAt: entry.estimates?.[mode] ? Date.parse(entry.estimates[mode].estimated_at) : undefined,
    queryFn: () => api.post<Estimate>("/collectables/queue/value", { q: entry.q, condition: entry.condition, mode }),
    staleTime: 3_600_000, retry: false, refetchOnWindowFocus: false,
  })) })
  useEffect(() => {
    let changed = false
    const next = entries.map(entry => {
      const index = active.findIndex(e => e.id === entry.id)
      const estimate = index >= 0 ? valuations[index]?.data : undefined
      if (!estimate || entry.estimates?.[mode]?.estimated_at === estimate.estimated_at) return entry
      changed = true
      return { ...entry, estimates: { ...entry.estimates, [mode]: estimate } }
    })
    if (changed) {
      // Persist completed query results as durable card target snapshots, guarded by estimate timestamp.
      // oxlint-disable-next-line react/set-state-in-effect -- Synchronizes remote estimates with browser storage and saved entry state.
      try { localStorage.setItem(key, JSON.stringify(next)); setEntries(next) }
      catch { setError("Unable to save automatic estimates in this browser.") }
    }
  }, [entries, active, valuations, mode])
  function save(next: Entry[]) {
    try { localStorage.setItem(key, JSON.stringify(next)); setEntries(next); setError(""); if (selected && !next.some(e => e.id === selected && e.enabled)) setSelected(""); return true }
    catch { setError("Unable to save card targets in this browser. Check browser storage settings."); return false }
  }
  const matches = new Map<string, { listing: Match; entries: { entry: Entry; match: Match }[] }>()
  scans.forEach((scan, i) => {
    if (selected && active[i].id !== selected) return
    scan.data?.rows.forEach(listing => {
      const existing = matches.get(listing.item_id)
      if (existing) existing.entries.push({ entry: active[i], match: listing })
      else matches.set(listing.item_id, { listing, entries: [{ entry: active[i], match: listing }] })
    })
  })
  const rows = [...matches.values()].filter(r => !dealsOnly || r.entries.some(e => e.match.deal))
    .sort((a, b) => Number(b.entries.some(e => e.match.deal)) - Number(a.entries.some(e => e.match.deal)) || (a.listing.delivered_price ?? Infinity) - (b.listing.delivered_price ?? Infinity))
  const fetching = scans.some(s => s.isFetching) || valuations.some(v => v.isFetching)
  const columns: ColumnDef<Entry>[] = [
    { accessorKey: "q", header: "Card search", cell: ({ row }) => <span className="block max-w-96 truncate" title={row.original.q}>{row.original.q}</span> },
    { accessorKey: "condition", header: "Condition", cell: ({ row }) => row.original.condition === "query" ? "From query" : row.original.condition },
    { accessorKey: "expected_value", header: "Fair value", cell: ({ row }) => money(row.original.expected_value) },
    { id: "estimate", header: "Estimate", accessorFn: e => e.estimates?.live?.value, cell: ({ row }) => {
      const estimate = row.original.estimates?.live
      return <span title={estimate ? `${estimate.source === "sold" ? "Sold" : "Asking"} prices · ${estimate.count} comparables · ${estimate.condition} · ${new Date(estimate.estimated_at).toLocaleString()} · ${estimate.note}` : "No saved estimate"}>{money(estimate?.value ?? null)}</span>
    } },
    { id: "matches", header: "Listings", accessorFn: e => scans[active.findIndex(a => a.id === e.id)]?.data?.rows.length ?? null },
    { id: "status", header: "Status", accessorFn: e => e.enabled ? "Active" : "Paused", cell: ({ row }) => {
      const index = active.findIndex(e => e.id === row.original.id)
      const scan = scans[index], valuation = valuations[index]
      const failed = scan?.isError || valuation?.isError
      return <span className={failed ? "text-destructive" : "text-muted-foreground"} title={failed ? `${scan?.isError ? errorText(scan.error) : "Estimate unavailable"}. Open matching offerings to retry.` : scan?.data ? `Scanned ${new Date(scan.data.fetched_at).toLocaleString()}${scan.data.possibly_truncated ? " · Result limit reached" : ""}` : undefined}>{!row.original.enabled ? "Paused" : failed ? "Retry needed" : scan?.isFetching || valuation?.isFetching ? "Scanning…" : "Active"}</span>
    } },
    { id: "actions", header: "Actions", enableSorting: false, cell: ({ row }) => {
      const entry = row.original
      return <div className="flex items-center gap-1">
        <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => save(entries.map(v => v.id === entry.id ? { ...v, enabled: !v.enabled } : v))}>{entry.enabled ? "Pause" : "Resume"}</Button>
        <Button size="icon" variant="ghost" className="size-7" aria-label={`Edit ${entry.q}`} onClick={() => { setEditing(entry.id); setDraft({ q: entry.q, expected_value: entry.expected_value?.toString() ?? "", condition: entry.condition }); setFormOpen(true) }}><Pencil className="size-3.5" /></Button>
        <Button size="icon" variant="ghost" className="size-7" aria-label={`Delete ${entry.q}`} onClick={() => save(entries.filter(v => v.id !== entry.id))}><Trash2 className="size-3.5" /></Button>
      </div>
    } },
  ]
  const groups = active.filter(entry => !selected || entry.id === selected).map(entry => {
    const listings = rows.flatMap(row => {
      const match = row.entries.find(item => item.entry.id === entry.id)?.match
      return match && (!dealsOnly || match.deal) && (!activeOnly || passesListingChecks(reviewedListing(match), entry.q, { profile: "card-watchlist", cosmic: false, auctions: false, grade: "all", hours: 0, now })) ? [match] : []
    })
    const totals = listings.flatMap(listing => listing.delivered_price == null ? [] : [listing.delivered_price])
    return { entry, listings, lowest: totals.length ? Math.min(...totals) : null }
  }).filter(group => !activeOnly || group.listings.length > 0)
  type CardGroup = typeof groups[number]
  const listingColumns: QueryColumn<CardGroup>[] = [
    { key: "name", label: "Card search", value: row => row.entry.q },
    { key: "condition", label: "Condition", value: row => row.entry.condition === "query" ? "From query" : row.entry.condition },
    { key: "listings", label: "Listings", numeric: true, value: row => row.listings.length },
    { key: "deals", label: "Deals", numeric: true, value: row => row.listings.filter(listing => listing.deal).length },
    { key: "price-lowest", label: "Lowest delivered", numeric: true, value: row => row.lowest, render: row => money(row.lowest) },
    { key: "price-fair", label: "Fair value", numeric: true, value: row => row.entry.expected_value ?? row.entry.estimates?.live?.value, render: row => money(row.entry.expected_value ?? row.entry.estimates?.live?.value ?? null) },
  ]
  return <div className="space-y-3">
    {!showOfferings && <>
    <DataTable columns={columns} data={entries} pageSize={0} getRowId={e => e.id} searchPlaceholder="Search watched cards…" emptyMessage="No cards yet. Add a card search to get started." toolbar={<>
      <Button size="sm" onClick={() => { setEditing(null); setDraft(blank); setFormOpen(true) }}><Plus className="size-3.5" />Add card</Button>
      <Button size="sm" variant="outline" disabled={!active.length || fetching} onClick={() => { valuations.forEach(v => void v.refetch()) }}>{fetching ? "Refreshing…" : "Refresh estimates"}</Button>
      <Button asChild size="sm" variant="outline"><Link to="/collectables/queries?query=card-watchlist">Matching offerings</Link></Button>
    </>} />
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    <Dialog open={formOpen} onOpenChange={setFormOpen}><DialogContent><DialogHeader><DialogTitle>{editing ? "Edit card" : "Add card"}</DialogTitle><DialogDescription>Search terms, condition and optional fair value.</DialogDescription></DialogHeader>
    <form className="space-y-3" onSubmit={e => {
      e.preventDefault()
      const entry: Entry = { id: editing || crypto.randomUUID(), q: draft.q.trim(), expected_value: draft.expected_value === "" ? null : Number(draft.expected_value), condition: draft.condition, estimates: editing && entries.find(v => v.id === editing)?.q === draft.q.trim() && entries.find(v => v.id === editing)?.condition === draft.condition ? entries.find(v => v.id === editing)?.estimates : undefined, enabled: editing ? entries.find(v => v.id === editing)!.enabled : true }
      if (!entry.q) { setError("Enter a card search query."); return }
      if (entry.expected_value != null && (!Number.isFinite(entry.expected_value) || entry.expected_value <= 0)) { setError("Enter an expected value greater than zero."); return }
      if (!editing && entries.length >= 20) { setError("Cards supports up to 20 card types. Remove an entry before adding another."); return }
      if (save(editing ? entries.map(v => v.id === editing ? entry : v) : [...entries, entry])) { setDraft(blank); setEditing(null); setFormOpen(false) }
    }}>
      <label className="block space-y-2 text-sm">Search query<Input required maxLength={100} placeholder="sebastian walcott 1st bowman auto /499" value={draft.q} onChange={e => setDraft({ ...draft, q: e.target.value })} /></label>
      <label className="block space-y-2 text-sm">Condition<select aria-label="Condition" className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm" value={draft.condition} onChange={e => setDraft({ ...draft, condition: e.target.value })}><option value="query">Use query (PSA grade or ungraded)</option>{conditions.map(c => <option key={c} value={c}>{c === "ungraded" ? "Ungraded" : c}</option>)}</select></label>
      <p className="text-xs text-muted-foreground">Include “PSA 10” or “ungraded” in your query, or select a condition. Queries without a PSA grade default to ungraded.</p>
      <label className="block space-y-2 text-sm">Personal fair value ($)<Input type="number" min="0.01" max="10000000" step="0.01" placeholder="Optional — e.g. 200" value={draft.expected_value} onChange={e => setDraft({ ...draft, expected_value: e.target.value })} /></label>
      <Button type="submit">{editing ? "Save changes" : "Add to Cards"}</Button>{editing && <Button type="button" variant="ghost" onClick={() => { setEditing(null); setDraft(blank); setFormOpen(false) }}>Cancel</Button>}
    </form>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </DialogContent></Dialog>
    </>}
    {showOfferings && <section className="space-y-4" aria-label="Matching eBay offerings">
      <QueryMethodology items={[
        "Enabled card targets from your browser’s watchlist; paused targets are excluded. Each search uses its saved query and condition. There is no universal rookie, autograph, refractor, year or print-run requirement.",
        "Explicit PSA conditions select that grade. Use query reads the PSA grade from the search or defaults to ungraded. US-located baseball listings, up to 10,000 per target; auctions and Buy It Now are included.",
        "Rows group listings by card search. Duplicate listings count once within a search but may appear under multiple matching searches. Active results only keeps searches with a live listing passing the saved-query, condition and price checks.",
        "Deals only requires a known USD price plus shipping at least 20% below personal fair value, or the saved automatic estimate when no personal value is set. Unknown shipping cannot qualify; tax is excluded. Auctions use current bids.",
        "Automatic estimates may use sold prices or asking prices; inspect the source. They are not the verified-sale-only estimates from Auctions - Discounts Auto. Displayed dollars are rounded; calculations retain precision.",
        "Search listings refreshes enabled targets and estimates. Progress counts completed listing searches, including failures. Auto refresh runs every five minutes while this page is open. Prices can change after a scan.",
        "Card targets, personal values and estimates are saved in this browser. Listing results are cached in this browser; no Bowman/Cosmic median history is written.",
      ]}><Link className="inline-block pb-2 text-primary underline" to="/collectables/watchlist?list=cards">Manage card searches and fair values</Link></QueryMethodology>
      <QueryToolbar>
        {queryControls}
        <label className="grid min-w-40 gap-1 text-xs font-medium text-muted-foreground">Card type
          <select aria-label="Card type" className="h-9 w-48 rounded-md border bg-background px-2 text-sm text-foreground" value={selected} onChange={e => setSelected(e.target.value)}><option value="">All active cards</option>{active.map(e => <option key={e.id} value={e.id}>{e.q}</option>)}</select>
        </label>
        <Button variant={activeOnly ? "default" : "outline"} aria-pressed={activeOnly} onClick={() => setActiveOnly(value => !value)}>Active results only</Button>
        <Button variant={dealsOnly ? "default" : "outline"} aria-pressed={dealsOnly} onClick={() => setDealsOnly(value => !value)}>Deals only</Button>
        <Button variant={auto ? "default" : "outline"} aria-pressed={auto} title="Refresh enabled searches every five minutes while this page is open" onClick={() => { setAuto(value => !value); writeQuerySession(["offerings-auto"], !auto) }}>Auto · 5 min</Button>
        <Button disabled={!active.length || fetching} onClick={() => { scans.forEach(s => void s.refetch()); valuations.forEach(v => void v.refetch()) }}>Search listings</Button>
        <QueryScanProgress progress={scanProgress.progress} unit="card searches" />
      </QueryToolbar>
      {error && <p role="alert" className="text-destructive">{error}</p>}
      {!cacheAvailable && <p role="status" className="text-sm text-muted-foreground">Results loaded, but browser storage could not save them. Reloading may lose these results.</p>}
      {scans.map((scan, i) => scan.isError ? <p key={active[i].id} role="alert" className="text-sm text-destructive">{active[i].q}: {errorText(scan.error)} Use Search listings to retry.</p> : scan.data?.possibly_truncated ? <p key={active[i].id} className="text-xs text-muted-foreground">{active[i].q}: result limit reached; narrow the query for full coverage.</p> : null)}
      {!active.length && <p className="rounded-lg border border-dashed p-4 text-sm">No active card searches. Add or resume a search in your card watchlist.</p>}
      {!fetching && !!active.length && !rows.length && <p className="rounded-lg border border-dashed p-4 text-sm">No matching offerings. Adjust your card search or turn off Deals only.</p>}
      <QueryResultsTable rows={groups} columns={listingColumns} rowLabel="card searches" getId={row => row.entry.id} getName={row => row.entry.q} renderExpanded={({ entry, listings }) => <div className="space-y-3 p-4">
        <h3 className="font-semibold">{entry.q} · {listings.length} listings</h3>
        {!listings.length && <p className="text-sm text-muted-foreground">{scans[active.findIndex(item => item.id === entry.id)]?.isFetching ? "Searching listings…" : "No matching listings for this search and filter."}</p>}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{listings.map(r => <CardTile key={r.item_id} row={r} playerName={entry.q} filters={{ profile: "card-watchlist", cosmic: false, auctions: false, grade: "all", hours: 0, now }}>
          <p className={`text-sm ${r.deal ? "font-semibold text-green-700 dark:text-green-400" : "text-muted-foreground"}`}>{r.deal ? r.auction_candidate ? "Auction candidate" : "Good deal" : "Matches search"}{r.discount_pct != null && ` · ${r.discount_pct.toFixed(1)}% below ${entry.expected_value != null ? "your fair value" : "automatic estimate"}`}</p>
        </CardTile>)}</div>
      </div>} />
    </section>}
  </div>
}
