import { useStatScale } from "@/modules/research/components/StatScale"
import type { ProjectionTable } from "@/modules/research/api"
/**
 * Fantasy module API: types for /api/fantasy/* (see docs/API.md) plus TanStack Query hooks.
 *
 * Yahoo-backed reads go through `useYahooQuery`, which is disabled until /api/health reports
 * `yahoo_configured`, and supports a cache-bypassing `refresh()` (`?refresh=true`).
 * In dev, `?mock=1` serves Yahoo endpoints from ./dev/mocks (see mockEnabled()).
 */
import {
  hashKey,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from "@tanstack/react-query"
import { useCallback } from "react"
import { toast } from "sonner"
import { api, ApiError, errorText, type QueryParams } from "@/lib/api"

// ── Types ─────────────────────────────────────────────────────────────────────

export type ScoringMethod = "categories" | "points" | "roto"

export interface Health {
  status: string
  season: number
  yahoo_configured: boolean
}

export interface League {
  league_id: string
  team_name: string
  name: string
  scoring_method: ScoringMethod | string
  num_teams: number
  draft_status: string
  league_key: string
}

export interface RosterPlayer {
  slot: string
  name: string
  team: string
  positions: string
  status: string
  player_key: string
}

export interface AlertRow {
  league: string
  my_team: string
  name: string
  mlb_team: string
  positions: string
  status?: string
  slot: string
  player_key: string
  probable?: boolean
}

export interface EmptySlot {
  league: string
  league_id: string
  my_team: string
  slot: string
  empty_count: number
  filled: number
  expected: number
}

export interface AllRosters {
  teams: Record<string, Record<string, string | null>>
  slots: string[]
}

export interface TopAvailablePlayer {
  league: string
  my_team: string
  type: "batter" | "pitcher"
  rank: number
  name: string
  team: string
  positions: string
  status: string
  pct_owned: number | null
  player_key: string
  [stat: string]: unknown
}

export interface Upgrade {
  league: string
  my_team: string
  available: string
  avail_curr_score: number | null
  avail_proj_score: number | null
  avail_pct_owned: number | null
  rostered: string
  rostered_curr_score: number | null
  rostered_proj_score: number | null
  rostered_slot: string
  curr_improvement: number | null
  proj_improvement: number | null
}

export interface MatchupStat {
  stat_id: string
  name: string
  sort_order: number | string
  mine: string | null
  theirs: string | null
  winning: "me" | "them" | "tie" | null
}

export interface MatchupScore {
  league: string
  league_id: string
  my_team: string
  scoring_method: string
  week: number | string
  opponent: string
  start: string
  end: string
  status: string
  my_points: string | number | null
  opp_points: string | number | null
  stats: MatchupStat[]
}

export interface AutoStartResult {
  date: string
  league: string
  my_team: string
  started: string | null
  started_from: string | null
  benched: string | null
  benched_from: string | null
  status: "ok" | "error"
  error: string | null
}

export interface Matchup {
  week: number
  start: string
  end: string
  you: string
  opponent: string
  opponent_key: string
}

export interface StandingRow {
  rank: number
  team: string
  wins: number
  losses: number
  ties: number
  pct: number
  gb: string | number
}

export interface PlayerRow {
  name: string
  team: string
  positions: string
  status: string
  player_key: string
  headshot_url?: string
}

export interface AvailablePlayer extends PlayerRow {
  pct_owned: number | null
  is_pitcher: boolean
  projections: Record<string, number | null>
}

export interface TxnPlayer {
  name: string
  team: string
  positions: string
  player_key?: string
}

export interface Transaction {
  transaction_key: string
  type: string
  status: string
  team_name: string
  date: string
  faab_bid: string | number | null
  waiver_priority: number | null
  adds: TxnPlayer[]
  drops: TxnPlayer[]
}

export type StatDict = Record<string, string | number | null>

export interface Availability {
  league_id: string
  league_name: string
  my_team: string
  avail_status: "mine" | "owned" | "waivers" | "fa" | "unknown"
  label: string
  available: boolean
}

export interface PlayerLookup {
  player: PlayerRow
  is_pitcher: boolean
  fg_id: string | number | null
  pct_owned: number | null
  availability: Availability[]
  current_stats: StatDict
  historical_stats: { season: number; stats: StatDict }[]
  projections_by_system: Record<string, StatDict>
  composite_projection: StatDict
}

export interface ActionResult {
  success: boolean
  message: string
}

export interface DraftSystem {
  key: string
  label: string
  preseason_only: boolean
}

export interface DraftSystems {
  systems: DraftSystem[]
  scoring_types: ScoringMethod[]
  scoring: Record<string, { batting: unknown; pitching: unknown }>
}

export type Cached<T> = T & { cached_age?: number | null }

// ── Mock mode (dev only) ──────────────────────────────────────────────────────

const MOCK_KEY = "fantasy-mock"

/** Dev-only: `?mock=1` turns on fixture data for Yahoo endpoints for this tab, `?mock=0` turns it off. */
export function mockEnabled(): boolean {
  if (!import.meta.env.DEV) return false
  try {
    const flag = new URLSearchParams(window.location.search).get("mock")
    if (flag === "1") sessionStorage.setItem(MOCK_KEY, "1")
    if (flag === "0") sessionStorage.removeItem(MOCK_KEY)
    return sessionStorage.getItem(MOCK_KEY) === "1"
  } catch {
    return false
  }
}

async function yget<T>(path: string, params?: QueryParams): Promise<T> {
  if (import.meta.env.DEV && mockEnabled()) {
    const { mockGet } = await import("./dev/mocks")
    return mockGet(path, params) as Promise<T>
  }
  return api.get<T>(path, params)
}

async function ypost<T>(path: string, body?: unknown, params?: QueryParams): Promise<T> {
  if (import.meta.env.DEV && mockEnabled()) {
    const { mockPost } = await import("./dev/mocks")
    return mockPost(path, body) as Promise<T>
  }
  return api.post<T>(path, body, { params })
}

// ── Health / Yahoo gate ───────────────────────────────────────────────────────

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const h = await api.get<Health>("/health")
      return mockEnabled() ? { ...h, yahoo_configured: true } : h
    },
    staleTime: 60_000,
  })
}

export const useYahooConfigured = () => useHealth().data?.yahoo_configured === true

/** True when an error means Yahoo isn't usable (503: not configured / auth failed). */
export const isYahooUnavailable = (err: unknown) => err instanceof ApiError && err.status === 503

/** Best message for a thrown error, including the `{success:false, message}` body of failed actions. */
export function actionErrorText(err: unknown): string {
  if (err instanceof ApiError && err.body && typeof err.body === "object") {
    const b = err.body as { message?: unknown; error?: unknown }
    if (typeof b.message === "string") return b.message
    if (typeof b.error === "string") return b.error
  }
  return errorText(err)
}

// ── Yahoo query helper with ?refresh=true support ─────────────────────────────

/** Query hashes whose next fetch should bypass the server cache. */
const pendingRefresh = new Set<string>()

/** Re-fetch every query under `prefix`, bypassing the server's TTL cache. */
export async function refreshQueries(qc: QueryClient, prefix: QueryKey, exact = false) {
  for (const q of qc.getQueryCache().findAll({ queryKey: prefix, exact })) {
    if (q.isActive()) pendingRefresh.add(q.queryHash)
  }
  await qc.refetchQueries({ queryKey: prefix, exact, type: "active" })
}

interface YahooQueryOptions {
  enabled?: boolean
  staleTime?: number
}

function useYahooQuery<T>(key: QueryKey, path: string, params?: QueryParams, opts: YahooQueryOptions = {}) {
  const configured = useYahooConfigured()
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: key,
    queryFn: ({ queryKey }) => {
      const hash = hashKey(queryKey)
      const refresh = pendingRefresh.delete(hash)
      return yget<T>(path, refresh ? { ...params, refresh: true } : params)
    },
    enabled: configured && (opts.enabled ?? true),
    staleTime: opts.staleTime,
  })
  const refresh = useCallback(() => refreshQueries(qc, key, true), [qc, key])
  return { ...query, refresh }
}

export type YahooQuery<T> = ReturnType<typeof useYahooQuery<T>>

// ── Query keys ────────────────────────────────────────────────────────────────

export const fk = {
  all: ["fantasy"] as const,
  leagues: ["fantasy", "leagues"] as const,
  dashboard: ["fantasy", "dashboard"] as const,
  dash: (name: string, ...rest: unknown[]) => ["fantasy", "dashboard", name, ...rest] as const,
  league: (id: string) => ["fantasy", "league", id] as const,
  leagueQ: (id: string, name: string, ...rest: unknown[]) => ["fantasy", "league", id, name, ...rest] as const,
  players: (name: string, q: string) => ["fantasy", "players", name, q] as const,
  draft: (name: string, params?: unknown) => ["fantasy", "draft", name, params] as const,
}

// ── Leagues & dashboard ───────────────────────────────────────────────────────

export const useLeagues = () =>
  useYahooQuery<Cached<{ leagues: League[] }>>(fk.leagues, "/fantasy/leagues", undefined, { staleTime: 600_000 })

/** Map league display name → League (alert rows only carry the league name). */
export function useLeagueLookup() {
  const leagues = useLeagues().data?.leagues ?? []
  return {
    leagues,
    byName: (name: string) => leagues.find((l) => l.name === name),
    byId: (id: string | undefined) => leagues.find((l) => l.league_id === id),
  }
}

const useDash = <T>(name: string, staleTime: number, params?: QueryParams, enabled = true) =>
  useYahooQuery<Cached<T>>(fk.dash(name, params), `/fantasy/dashboard/${name}`, params, { staleTime, enabled })

export type AlertKind =
  | "il-candidates"
  | "dtd-candidates"
  | "il-overflow"
  | "benched-starters"
  | "lineup-scratches"

export const useAlerts = (kind: AlertKind) => useDash<{ candidates: AlertRow[] }>(kind, 120_000)
export const useEmptySlots = () => useDash<{ empty_slots: EmptySlot[] }>("empty-slots", 300_000)
export const useAllRosters = () => useDash<{ rosters: AllRosters }>("rosters", 120_000)
export const useTopAvailable = (withStats: boolean, n = 5) =>
  useDash<{ players: TopAvailablePlayer[] }>(withStats ? "top-available-with-stats" : "top-available", withStats ? 600_000 : 300_000, { n })
export const useUpgrades = (projSystem: string, n = 5) =>
  useDash<{ upgrades: Upgrade[] }>("upgrades", 600_000, { n, proj_system: projSystem })
export const useMatchupScores = () => useDash<{ matchups: MatchupScore[] }>("matchup-scores", 300_000)

/** Standings for every league (for rank/record on league cards). */
export function useAllStandings(leagues: League[]) {
  const configured = useYahooConfigured()
  return useQueries({
    queries: leagues.map((l) => ({
      queryKey: fk.leagueQ(l.league_id, "standings"),
      queryFn: () => yget<Cached<{ standings: StandingRow[] }>>(`/fantasy/leagues/${l.league_id}/standings`),
      enabled: configured,
      staleTime: 300_000,
    })),
  })
}

// ── Per league ────────────────────────────────────────────────────────────────

const useLeagueQuery = <T>(id: string, name: string, staleTime: number, params?: QueryParams, enabled = true) =>
  useYahooQuery<Cached<T>>(fk.leagueQ(id, name, params), `/fantasy/leagues/${id}/${name}`, params, {
    staleTime,
    enabled: enabled && !!id,
  })

export const useRoster = (id: string) => useLeagueQuery<{ roster: RosterPlayer[] }>(id, "roster", 60_000)
export const useOpponentRoster = (id: string) => useLeagueQuery<{ roster: RosterPlayer[] }>(id, "opponent-roster", 300_000)
export const useMatchup = (id: string) => useLeagueQuery<{ matchup: Matchup | Record<string, never> }>(id, "matchup", 300_000)
export const useStandings = (id: string) => useLeagueQuery<{ standings: StandingRow[] }>(id, "standings", 300_000)
export const useTransactions = (id: string) => useLeagueQuery<{ transactions: Transaction[] }>(id, "transactions", 60_000)
export const useAvailable = (
  id: string,
  p: { mode: "waivers" | "fa"; position?: string; proj_system: string; count: number },
  enabled = true,
) => useLeagueQuery<{ players: AvailablePlayer[] }>(id, "available-with-projections", 120_000, p, enabled)

export function useLeagueSearch(id: string, q: string) {
  const configured = useYahooConfigured()
  return useQuery({
    queryKey: fk.leagueQ(id, "search", q),
    queryFn: () => yget<{ players: PlayerRow[] }>(`/fantasy/leagues/${id}/search`, { q }),
    enabled: configured && q.length >= 2,
    staleTime: 30_000,
  })
}

// ── Players (cross-league) ────────────────────────────────────────────────────

export function useAutocomplete(q: string) {
  const configured = useYahooConfigured()
  return useQuery({
    queryKey: fk.players("autocomplete", q),
    queryFn: () => yget<{ players: PlayerRow[] }>("/fantasy/players/autocomplete", { q }),
    enabled: configured && q.length >= 2,
    staleTime: 60_000,
    placeholderData: (prev) => prev,
  })
}

export function usePlayerLookup(q: string) {
  const configured = useYahooConfigured()
  return useQuery({
    queryKey: fk.players("lookup", q),
    queryFn: () => yget<PlayerLookup>("/fantasy/players/lookup", { q }),
    enabled: configured && q.length >= 2,
    staleTime: 120_000,
  })
}

// ── Draft ─────────────────────────────────────────────────────────────────────

export const useDraftSystems = () =>
  useQuery({
    queryKey: fk.draft("systems"),
    queryFn: () => api.get<DraftSystems>("/fantasy/draft/systems"),
    staleTime: Infinity,
  })

// ── Mutations ─────────────────────────────────────────────────────────────────

export type LeagueAction =
  | { kind: "add"; player: string; drop?: string; faab?: number }
  | { kind: "drop"; player: string }
  | { kind: "move"; player: string; position: string; date?: string }
  | { kind: "bench"; player: string }
  | { kind: "start"; player: string }
  | { kind: "il"; player: string }
  | { kind: "swap"; player1: string; player2: string }

function pendingLabel(a: LeagueAction): string {
  switch (a.kind) {
    case "add":
      return `Adding ${a.player}…`
    case "drop":
      return `Dropping ${a.player}…`
    case "move":
      return `Moving ${a.player} to ${a.position}…`
    case "bench":
      return `Benching ${a.player}…`
    case "start":
      return `Starting ${a.player}…`
    case "il":
      return `Moving ${a.player} to IL…`
    case "swap":
      return `Swapping ${a.player1} ↔ ${a.player2}…`
  }
}

/** Lineup / roster actions for one league. Shows loading → success/error toasts and refreshes league + dashboard data. */
export function useLeagueAction(leagueId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ kind, ...body }: LeagueAction) =>
      ypost<ActionResult>(`/fantasy/leagues/${leagueId}/${kind}`, body),
    onMutate: (a) => ({ toastId: toast.loading(pendingLabel(a)) }),
    onSuccess: (res, _a, ctx) => {
      if (res.success) toast.success(res.message, { id: ctx?.toastId })
      else toast.error(res.message, { id: ctx?.toastId })
    },
    onError: (err, _a, ctx) => toast.error("Action failed", { id: ctx?.toastId, description: actionErrorText(err) }),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: fk.league(leagueId) })
      void qc.invalidateQueries({ queryKey: fk.dashboard })
    },
  })
}

export function useAutoStartPitchers() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (days: number) =>
      ypost<{ results: AutoStartResult[]; total: number }>("/fantasy/dashboard/auto-start-pitchers", {}, { days }),
    onSuccess: (res) => {
      if (res.results.some((r) => r.status === "ok")) {
        void qc.invalidateQueries({ queryKey: fk.dashboard })
        void qc.invalidateQueries({ queryKey: ["fantasy", "league"] })
      }
    },
  })
}

// Projection valuations do not require a Yahoo connection.
export const useFantasyProjections = (kind: string, system: string, season?: number) => {
  const [scale] = useStatScale()
  return useQuery({
    queryKey: ["fantasy", "projections", kind, system, season, scale],
    queryFn: ({ signal }) => api.get<ProjectionTable>("/fantasy/draft/leaderboard", { kind, system, season, scale }, { signal }),
    refetchInterval: (query) => query.state.data?.refreshing ? 2_000 : false,
  })
}
