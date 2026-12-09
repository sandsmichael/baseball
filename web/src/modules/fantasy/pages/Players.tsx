import { ExternalLink, Search, UserSearch } from "lucide-react"
import { Link, useSearchParams } from "react-router"
import { EmptyState } from "@/components/data/EmptyState"
import { ErrorState } from "@/components/data/ErrorState"
import { PageHeader } from "@/components/layout/PageHeader"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api"
import { cn } from "@/lib/utils"
import { isYahooUnavailable, useDraftSystems, useHealth, usePlayerLookup, type Availability, type PlayerLookup, type StatDict } from "../api"
import { SectionCard, StatusBadge, ToneBadge } from "../components/common"
import { PlayerAutocomplete } from "../components/PlayerAutocomplete"
import { YahooGate, YahooSetup } from "../components/YahooGate"
import { fmtStat, shortLeague, type Tone } from "../lib"
import { StatLabel } from "@/components/data/StatLabel"

const BAT_STAT = ["G", "PA", "AB", "H", "HR", "RBI", "R", "SB", "AVG", "OBP", "SLG", "OPS", "wRC+", "WAR", "BB%", "K%", "EV", "Barrel%", "HardHit%"]
const PIT_STAT = ["G", "GS", "IP", "W", "L", "SV", "HLD", "SO", "BB", "ERA", "WHIP", "FIP", "xERA", "K/9", "BB/9", "HR/9"]
const BAT_PROJ = ["PA", "AB", "H", "HR", "RBI", "R", "SB", "AVG", "OBP", "SLG", "OPS", "wRC+", "BB%", "K%"]
const PIT_PROJ = ["IP", "W", "L", "SV", "HLD", "SO", "BB", "ERA", "WHIP", "FIP", "K/9", "BB/9"]

interface StatLine {
  label: string
  stats: StatDict
  highlight?: boolean
}

function StatTable({ rows, cols }: { rows: StatLine[]; cols: string[] }) {
  const active = cols.filter((c) => rows.some((r) => r.stats[c] != null))
  if (!rows.length || !active.length) return <p className="text-sm text-muted-foreground">No data.</p>
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-sm">
        <thead className="bg-muted text-xs text-muted-foreground">
          <tr className="border-b">
            <th className="sticky left-0 z-10 bg-muted px-3 py-2 text-left font-medium" />
            {active.map((c) => (
              <th key={c} className="px-2 py-2 text-right font-medium whitespace-nowrap">
                <StatLabel statKey={c} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className={cn("border-b last:border-0", r.highlight ? "bg-primary/[0.06] font-medium" : "hover:bg-muted/40")}>
              <td className={cn("sticky left-0 z-10 px-3 py-1.5 text-xs font-medium whitespace-nowrap", r.highlight ? "bg-[color-mix(in_oklch,var(--primary)_6%,var(--background))]" : "bg-background")}>
                {r.label}
              </td>
              {active.map((c) => (
                <td key={c} className="tabular px-2 py-1.5 text-right whitespace-nowrap">
                  {fmtStat(c, r.stats[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const AVAIL: Record<Availability["avail_status"], { tone: Tone; label: string }> = {
  mine: { tone: "accent", label: "On your team" },
  fa: { tone: "good", label: "Free agent" },
  waivers: { tone: "info", label: "Waivers" },
  owned: { tone: "muted", label: "Owned" },
  unknown: { tone: "neutral", label: "Unknown" },
}

function AvailabilityList({ data }: { data: PlayerLookup }) {
  const avail = data.availability
  const open = avail.filter((a) => a.available)
  const mine = avail.filter((a) => a.avail_status === "mine")
  return (
    <SectionCard
      title="Availability"
      description={`Available in ${open.length} of ${avail.length} leagues${mine.length ? ` · yours in ${mine.length}` : ""}`}
      bodyClassName="p-0"
    >
      <ul className="divide-y">
        {avail.map((a) => {
          const s = AVAIL[a.avail_status] ?? AVAIL.unknown
          return (
            <li key={a.league_id} className={cn("flex items-center gap-3 px-4 py-2", a.available && "bg-emerald-500/[0.04]")}>
              <div className="min-w-0 flex-1">
                <Link to={`/fantasy/leagues/${a.league_id}/roster`} className="block truncate text-sm font-medium hover:underline">
                  {shortLeague(a.league_name)}
                </Link>
                <div className="truncate text-xs text-muted-foreground">{a.my_team}</div>
              </div>
              <div className="flex flex-col items-end gap-0.5">
                <ToneBadge tone={s.tone}>{s.label}</ToneBadge>
                {a.avail_status === "owned" && <span className="max-w-40 truncate text-xs text-muted-foreground">{a.label}</span>}
              </div>
              {a.available && (
                <Link
                  to={`/fantasy/leagues/${a.league_id}/waivers?mode=search&q=${encodeURIComponent(data.player.name)}`}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  Add
                </Link>
              )}
            </li>
          )
        })}
      </ul>
    </SectionCard>
  )
}

function PlayerResult({ data }: { data: PlayerLookup }) {
  const labels = new Map((useDraftSystems().data?.systems ?? []).map((s) => [s.key, s.label]))
  const p = data.player
  const pit = data.is_pitcher
  const season = useHealth().data?.season ?? "Current"
  const seasons: StatLine[] = [
    ...(Object.keys(data.current_stats).length ? [{ label: `${season}`, stats: data.current_stats, highlight: true }] : []),
    ...data.historical_stats.map((h) => ({ label: String(h.season), stats: h.stats })),
  ]
  const proj: StatLine[] = [
    ...Object.entries(data.projections_by_system).map(([k, v]) => ({ label: labels.get(k) ?? k, stats: v })),
    ...(Object.keys(data.composite_projection).length ? [{ label: "Composite", stats: data.composite_projection, highlight: true }] : []),
  ]
  const fgSlug = p.name.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-")
  return (
    <div className="space-y-4">
      <Card className="flex-row items-center gap-4 px-4">
        {p.headshot_url ? (
          <img src={p.headshot_url} alt="" className="size-16 shrink-0 rounded-full border bg-muted object-cover object-center" />
        ) : (
          <div className="flex size-16 shrink-0 items-center justify-center rounded-full bg-muted text-lg font-semibold text-muted-foreground">
            {p.name.split(" ").map((w) => w[0]).slice(0, 2).join("")}
          </div>
        )}
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight">{p.name}</h2>
            <StatusBadge status={p.status} />
            {data.pct_owned != null && <ToneBadge tone="info">{data.pct_owned.toFixed(0)}% owned</ToneBadge>}
          </div>
          <div className="text-sm text-muted-foreground">
            {p.team} · {p.positions} · {pit ? "Pitcher" : "Batter"}
          </div>
          {data.fg_id && (
            <div className="flex flex-wrap gap-3 text-xs">
              <Link to={`/research/players/${data.fg_id}`} className="font-medium text-primary hover:underline">
                Research profile
              </Link>
              <a
                href={`https://www.fangraphs.com/players/${fgSlug}/${data.fg_id}/stats`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline"
              >
                FanGraphs <ExternalLink className="size-3" />
              </a>
            </div>
          )}
        </div>
      </Card>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-4">
          <SectionCard title="Season stats">
            <StatTable rows={seasons} cols={pit ? PIT_STAT : BAT_STAT} />
          </SectionCard>
          <SectionCard title="Projections" description="Rest-of-season by system, with the average across systems">
            <StatTable rows={proj} cols={pit ? PIT_PROJ : BAT_PROJ} />
          </SectionCard>
        </div>
        <AvailabilityList data={data} />
      </div>
    </div>
  )
}

function LookupBody() {
  const [params, setParams] = useSearchParams()
  const q = params.get("q") ?? ""
  const res = usePlayerLookup(q)
  return (
    <div className="space-y-5">
      <PlayerAutocomplete key={q} initial={q} onSelect={(name) => setParams({ q: name })} className="max-w-xl" />
      {!q ? (
        <EmptyState icon={UserSearch} title="Look up any player" description="See where he's available across your leagues, his recent seasons and every projection system." />
      ) : res.isError ? (
        isYahooUnavailable(res.error) ? (
          <YahooSetup compact error={res.error} />
        ) : res.error instanceof ApiError && res.error.status === 404 ? (
          <EmptyState icon={Search} title={`No player found for “${q}”`} description="Try a different spelling or pick from the suggestions." />
        ) : (
          <ErrorState error={res.error} onRetry={() => void res.refetch()} />
        )
      ) : res.isPending ? (
        <div className="space-y-4" aria-busy>
          <Skeleton className="h-24 rounded-xl" />
          <p className="text-xs text-muted-foreground">Checking every league and pulling stats…</p>
          <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
            <Skeleton className="h-64 rounded-xl" />
            <Skeleton className="h-64 rounded-xl" />
          </div>
        </div>
      ) : (
        <PlayerResult data={res.data} />
      )}
    </div>
  )
}

export default function FantasyPlayers() {
  return (
    <>
      <PageHeader title="Players" description="Ownership across your leagues, season stats and projections for any player." />
      <YahooGate>
        <LookupBody />
      </YahooGate>
    </>
  )
}
