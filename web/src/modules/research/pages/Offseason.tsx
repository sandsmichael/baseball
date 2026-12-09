import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Link } from "react-router"
import { Globe2, RefreshCw } from "lucide-react"
import { api } from "@/lib/api"
import { PageHeader } from "@/components/layout/PageHeader"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { DataTable } from "@/components/data/DataTable"
import { Query } from "../components/Query"

type League = { id: number; name: string; code: string; cycle: string; season?: number; state?: string }
type Player = { id: number; name: string; team: string; group?: string; stats: Record<string, string | number>; prospect?: Prospect }
type Prospect = { name: string; prospect_id: string; org: string }
type Game = { id: number; start: string; status: string; live: boolean; inning: string; venue: string; teams: { name: string; score?: number }[] }
type Feed<T> = { updated_at: string } & T
const batting = { gamesPlayed: "G", plateAppearances: "PA", atBats: "AB", hits: "H", homeRuns: "HR", runs: "R", rbi: "RBI", stolenBases: "SB", baseOnBalls: "BB", strikeOuts: "SO", avg: "AVG", obp: "OBP", slg: "SLG", ops: "OPS" }
const pitching = { gamesPlayed: "G", gamesStarted: "GS", inningsPitched: "IP", wins: "W", losses: "L", saves: "SV", hits: "H", earnedRuns: "ER", baseOnBalls: "BB", strikeOuts: "SO", era: "ERA", whip: "WHIP" }
const control = "h-9 rounded-md border bg-background px-3 text-sm"
const normalized = (name: string) => name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
function today() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}` }
function useFeed<T>(path: string, params: Record<string, string | number>, interval: number | false, enabled = true) {
  return useQuery({ queryKey: ["offseason", path, params], queryFn: ({ signal }) => api.get<T>(`/research/offseason/${path}`, params, { signal }), staleTime: 0, refetchOnWindowFocus: true, refetchInterval: interval, enabled })
}

export default function Offseason() {
  const [leagueId, setLeagueId] = useState(131)
  const [day, setDay] = useState(today)
  const [seasonOverride, setSeason] = useState("")
  const [group, setGroup] = useState("hitting")
  const [gameType, setGameType] = useState("R")
  const [auto, setAuto] = useState(true)
  const [selectedGame, setGame] = useState<number | null>(null)
  const [prospectsOnly, setProspectsOnly] = useState(false)
  const [minimum, setMinimum] = useState(0)
  const leagues = useFeed<Feed<{ leagues: League[] }>>("leagues", {}, false)
  const league = leagues.data?.leagues.find(l => l.id === leagueId)
  const season = Number(seasonOverride || league?.season || new Date().getFullYear())
  const games = useFeed<Feed<{ games: Game[] }>>("games", { league_id: leagueId, day }, auto ? 30000 : false, !!day)
  const stats = useFeed<Feed<{ rows: Player[] }>>("stats", { league_id: leagueId, season, group, game_type: gameType }, auto ? 60000 : false, !!league?.season)
  const box = useFeed<Feed<{ rows: Player[] }>>(`games/${selectedGame}`, {}, auto ? 30000 : false, selectedGame !== null)
  const prospects = useFeed<{ rows: Prospect[] }>("prospects", { season }, false, !!league?.season)
  const prospectIndex = useMemo(() => {
    const index = new Map<string, Prospect[]>()
    for (const p of prospects.data?.rows ?? []) { const key = normalized(p.name); index.set(key, [...(index.get(key) ?? []), p]) }
    return index
  }, [prospects.data])
  function decorate(rows: Player[]) {
    return rows.map(row => ({ ...row, prospect: prospectIndex.get(normalized(row.name))?.length === 1 ? prospectIndex.get(normalized(row.name))![0] : undefined }))
      .filter(row => !prospectsOnly || !prospects.data || row.prospect)
  }
  const columns = useMemo<ColumnDef<Player>[]>(() => [
    { accessorKey: "name", header: "Player", cell: ({ row }) => <div className="min-w-36"><a className="font-medium hover:underline" href={`https://www.mlb.com/player/${row.original.id}`} target="_blank" rel="noreferrer">{row.original.name}</a>{row.original.prospect && <Link className="mt-0.5 block text-xs text-primary hover:underline" to={`/research/prospects/players/${encodeURIComponent(row.original.prospect.prospect_id)}?season=${season}`}>{row.original.prospect.org} · Prospect board match ↗</Link>}</div> },
    { accessorKey: "team", header: "Team" },
    ...Object.entries(group === "hitting" ? batting : pitching).filter(([key]) => !selectedGame || !["avg", "obp", "slg", "ops", "era", "whip"].includes(key)).map(([key, label]): ColumnDef<Player> => ({
      id: label, header: label, accessorFn: row => row.stats[key] ?? null,
      cell: ({ getValue }) => String(getValue() ?? "—"),
      sortingFn: (a, b, id) => { const av = Number(a.getValue(id)), bv = Number(b.getValue(id)); return (Number.isFinite(av) ? av : -Infinity) - (Number.isFinite(bv) ? bv : -Infinity) },
      meta: { numeric: true },
    })),
  ], [group, season, selectedGame])
  const selected = games.data?.games.find(g => g.id === selectedGame)
  return <>
    <PageHeader eyebrow="RESEARCH / AROUND THE DIAMOND" title={<span className="flex items-center gap-2"><Globe2 className="size-6" />Offseason baseball</span>}
      description="Follow prospects and pros through fall, winter, and international summer ball."
      actions={<><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)} />Auto-refresh</label><Button variant="outline" disabled={games.isFetching || stats.isFetching} onClick={() => { void games.refetch(); void stats.refetch(); void prospects.refetch(); if (selectedGame) void box.refetch() }}><RefreshCw className={`size-4 ${games.isFetching || stats.isFetching ? "animate-spin" : ""}`} />Refresh</Button></>} />
    <Query query={leagues}>{data => <div className="mb-6 grid grid-cols-2 gap-2 md:grid-cols-4">
      {data.leagues.map(l => <button key={l.id} onClick={() => { setLeagueId(l.id); setSeason(""); setGame(null) }} aria-pressed={leagueId === l.id} className={`rounded-lg border p-3 text-left transition-colors hover:bg-muted ${leagueId === l.id ? "border-primary bg-primary/5 ring-1 ring-primary" : "bg-card"}`}><span className="flex items-center justify-between text-sm font-semibold">{l.code}<span className="text-[10px] font-normal uppercase text-muted-foreground">{l.state === "inseason" ? "In season" : l.state}</span></span><span className="mt-1 block text-xs text-muted-foreground">{l.name}</span></button>)}
    </div>}</Query>
    <section className="mb-8">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-lg font-semibold">{league?.name ?? "League"} · Scoreboard</h2><p className="text-xs text-muted-foreground">{league?.cycle} · Dates use the league’s game date; start times are local to you.</p></div><div className="flex gap-2"><Input aria-label="Game date" type="date" value={day} onChange={e => { if (e.target.value) { setDay(e.target.value); setGame(null) } }} className="w-auto" /><Button variant="outline" onClick={() => { setDay(today()); setGame(null) }}>Today</Button></div></div>
      <Query query={games}>{data => <>
        {data.games.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{data.games.map(g => <button key={g.id} aria-pressed={selectedGame === g.id} onClick={() => setGame(g.id)} className={`rounded-lg border bg-card p-4 text-left hover:border-primary ${selectedGame === g.id ? "border-primary ring-1 ring-primary" : ""}`}><div className="mb-3 flex justify-between text-xs"><span className={g.live ? "font-semibold text-emerald-600 dark:text-emerald-400" : "text-muted-foreground"}>{g.live ? `● ${g.status} · ${g.inning}` : g.status}</span><span className="text-muted-foreground">{new Date(g.start).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</span></div>{g.teams.map((t, i) => <div key={i} className="flex justify-between gap-3 py-1 text-sm"><span>{t.name}</span><strong className="tabular-nums">{t.score ?? "—"}</strong></div>)}<div className="mt-3 flex justify-between text-xs text-muted-foreground"><span>{g.venue}</span><span>Box score →</span></div></button>)}</div> : <div className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">No games reported for {day}. Choose another date or league.</div>}
        <Freshness at={data.updated_at} cadence={auto ? "Scores refresh every 30 seconds" : "Auto-refresh paused"} />
      </>}</Query>
    </section>
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="text-lg font-semibold">{selectedGame ? "Game performances" : "League performances"}</h2><p className="text-xs text-muted-foreground">{selectedGame ? selected?.teams.map(t => t.name).join(" at ") : "Season totals for every player reported by the league. Click a column to sort."}</p></div>{selectedGame && <Button variant="outline" onClick={() => setGame(null)}>Back to season totals</Button>}</div>
      <div className="flex flex-wrap items-end gap-4 rounded-lg border bg-muted/25 p-3">
        <label className="grid gap-1 text-xs text-muted-foreground">Discipline<select aria-label="Discipline" className={control} value={group} onChange={e => { setGroup(e.target.value); setMinimum(0) }}><option value="hitting">Batting</option><option value="pitching">Pitching</option></select></label>
        {!selectedGame && <><label className="grid gap-1 text-xs text-muted-foreground">Season (starting year)<select aria-label="Season (starting year)" className={control} value={season} onChange={e => setSeason(e.target.value)}>{Array.from({ length: 12 }, (_, i) => new Date().getFullYear() - i).map(y => <option key={y} value={y}>{y}</option>)}</select></label><label className="grid gap-1 text-xs text-muted-foreground">Schedule<select aria-label="Schedule" className={control} value={gameType} onChange={e => setGameType(e.target.value)}><option value="R">Regular season</option><option value="P">Playoffs</option></select></label><label className="grid gap-1 text-xs text-muted-foreground">Minimum {group === "hitting" ? "PA" : "IP"}<Input className="w-24" type="number" min={0} step={1} value={minimum} onChange={e => setMinimum(Math.max(0, Number(e.target.value)))} /></label></>}
        <label className="flex h-9 items-center gap-2 text-sm"><input type="checkbox" checked={prospectsOnly && !!prospects.data} onChange={e => setProspectsOnly(e.target.checked)} disabled={!prospects.data} />Prospect board matches only</label>
      </div>
      <p className="text-xs text-muted-foreground">{prospects.isError ? "Prospect board unavailable; all player stats remain available. Retry with Refresh." : prospects.isPending ? "Loading prospect board matches…" : `Prospect links use unique normalized-name matches to the ${season} FanGraphs board, excluding graduates; unmatched players are not assumed to be veterans.`}</p>
      {selectedGame ? <Query query={box}>{data => <><DataTable key={`game-${group}-${selectedGame}`} columns={columns} data={decorate(data.rows.filter(r => r.group === (group === "hitting" ? "batting" : "pitching")))} searchPlaceholder="Find a player or team…" emptyMessage="No game stats reported for this selection yet." /><Freshness at={data.updated_at} cadence={auto ? "Box score refreshes every 30 seconds" : "Auto-refresh paused"} /></>}</Query>
        : <Query query={stats}>{data => <><DataTable key={`season-${group}-${season}-${leagueId}-${gameType}`} columns={columns} data={decorate(data.rows).filter(r => Number(r.stats[group === "hitting" ? "plateAppearances" : "inningsPitched"] ?? 0) >= minimum)} initialSorting={[{ id: group === "hitting" ? "OPS" : "ERA", desc: group === "hitting" }]} searchPlaceholder="Find a player or team…" emptyMessage="No player stats match these filters, or this season has not been reported." /><Freshness at={data.updated_at} cadence={auto ? "Season totals refresh every 60 seconds" : "Auto-refresh paused"} /></>}</Query>}
    </section>
    <p className="mt-6 border-t pt-4 text-xs leading-relaxed text-muted-foreground">Source: <a className="underline" href="https://statsapi.mlb.com/api/v1/league?sportId=17" target="_blank" rel="noreferrer">MLB StatsAPI</a>. Coverage and update speed vary by league; season totals may lag live box scores. Winter seasons use their starting year (e.g. 2026 covers winter 2026–27). Mexico’s summer league remains available for year-round research. MLB games are excluded.</p>
  </>
}
function Freshness({ at, cadence }: { at: string; cadence: string }) { return <p className="mt-2 text-xs text-muted-foreground">{cadence} · Feed fetched {new Date(at).toLocaleString()}</p> }
