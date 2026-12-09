import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query"
import type { TableResponse } from "@/components/data/columns"
import type { ServerColumn } from "@/components/data/ServerDataTable"
import { useStatScale } from "./components/StatScale"
import { api } from "@/lib/api"

export type Kind = "batting" | "pitching"
export type StatGroup = "standard" | "advanced" | "batted_ball" | "plate_discipline" | "statcast" | "value" | "velocity" | "pitch_quality"

export const STAT_GROUPS: { value: StatGroup; label: string }[] = [
  { value: "standard", label: "Standard" },
  { value: "advanced", label: "Advanced" },
  { value: "batted_ball", label: "Batted ball" },
  { value: "plate_discipline", label: "Plate discipline" },
  { value: "statcast", label: "Statcast" },
  { value: "value", label: "Value" },
]

/** Row of any table response: id fields + stat values keyed by column key. */
export type StatRow = Record<string, unknown>

export type StatTable = TableResponse<StatRow>

// ---------- Seasons ----------

export interface Seasons {
  first: number
  last: number
  default: number
  current: number
  statcast_first: number
}

export const useSeasons = () =>
  useQuery({
    queryKey: ["research", "seasons"],
    queryFn: () => api.get<Seasons>("/research/seasons"),
    staleTime: 60 * 60_000,
  })

// ---------- Players ----------

export interface PlayerSearchResult {
  id: number | null
  mlbam_id: number | null
  name: string
  first_season: number | null
  last_season: number | null
  years: string | null
}

export const usePlayerSearch = (q: string, limit = 10) =>
  useQuery({
    queryKey: ["research", "players", "search", q, limit],
    queryFn: ({ signal }) =>
      api.get<{ players: PlayerSearchResult[] }>("/research/players/search", { q, limit }, { signal }),
    enabled: q.trim().length >= 2,
    placeholderData: keepPreviousData,
    staleTime: 10 * 60_000,
  })

export interface PlayerBio {
  mlbam_id?: number | null
  Name?: string
  position?: string | null
  bats?: string | null
  throws?: string | null
  birth_date?: string | null
  birth_country?: string | null
  birth_city?: string | null
  birth_state?: string | null
  height?: string | null
  weight?: number | null
  debut?: string | null
  last_played?: string | null
  active?: boolean | null
  [key: string]: unknown
}

export type CareerTotals = Record<string, number | null> & { seasons?: number }

export interface PlayerProfile {
  name: string
  ids: { mlbam_id: number | null; IDfg: number | null; bbref_id: string | null; retro_id: string | null }
  bio: PlayerBio
  career: { batting?: CareerTotals | null; pitching?: CareerTotals | null }
  batting: StatTable
  pitching: StatTable
  statcast_batting: StatTable
  statcast_pitching: StatTable
  projections: { system: string; bat: StatTable; pit: StatTable }
}

export const usePlayer = (id: string | undefined, system: string) => {
  const [scale] = useStatScale()
  return useQuery({
    queryKey: ["research", "player", id, system, scale],
    queryFn: ({ signal }) => api.get<PlayerProfile>(`/research/players/${id}`, { system, scale }, { signal }),
    enabled: !!id,
  })
}

export const useComparisonPlayers = (ids: number[], system: string) =>
  useQueries({ queries: ids.map((id) => ({
    queryKey: ["research", "player", String(id), system],
    queryFn: ({ signal }: { signal: AbortSignal }) => api.get<PlayerProfile>(`/research/players/${id}`, { system }, { signal }),
    staleTime: 60_000,
  })) })

export interface ProjectionSystem {
  key: string
  label: string
  preseason_only: boolean
}

export const useProjectionSystems = () =>
  useQuery({
    queryKey: ["draft", "systems"],
    queryFn: () => api.get<{ systems: ProjectionSystem[] }>("/fantasy/draft/systems"),
    staleTime: 60 * 60_000,
  })

// ---------- Leaderboards / teams / statcast / standings ----------

export interface LeaderboardParams {
  season?: number
  group?: StatGroup
  min?: number | null
  limit?: number
}

export type Leaderboard = StatTable & { season: number; group: StatGroup; min_pa?: number; min_ip?: number; refreshing: boolean }

export function useLeaderboard(kind: Kind, { season: selectedSeason, group = "standard", min, limit }: LeaderboardParams) {
  const [scale] = useStatScale()
  const seasons = useSeasons()
  const season = selectedSeason ?? seasons.data?.default
  return useQuery({
    queryKey: ["research", "leaderboard", kind, season, group, min, limit, scale],
    queryFn: ({ signal }) =>
      api.get<Leaderboard>(
        `/research/leaderboards/${kind}`,
        { season, group, limit, scale, [kind === "batting" ? "min_pa" : "min_ip"]: min },
        { signal },
      ),
    enabled: season !== undefined || seasons.isError,
    // Keep filters smooth, but never show a different year's rows under the selected year.
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[3] === season && previousQuery?.queryKey[7] === scale ? previous : undefined,
    refetchInterval: (query) => query.state.data?.refreshing ? 2_000 : false,
  })
}

export type TeamTable = StatTable & { season: number; kind: Kind; group: StatGroup }

export const useTeams = (season: number | undefined, kind: Kind, group: StatGroup) =>
  useQuery({
    queryKey: ["research", "teams", season, kind, group],
    queryFn: ({ signal }) => api.get<TeamTable>("/research/teams", { season, kind, group }, { signal }),
    placeholderData: keepPreviousData,
  })

export type StandingsTable = TableResponse<StatRow> & { season: number }

export const useStandings = (season: number | undefined, enabled = true) =>
  useQuery({
    queryKey: ["research", "standings", season],
    queryFn: ({ signal }) => api.get<StandingsTable>("/research/standings", { season }, { signal }),
    enabled,
    placeholderData: keepPreviousData,
  })

export const useStatcast = (kind: Kind, season: number | undefined, minPa: number) =>
  useQuery({
    queryKey: ["research", "statcast", kind, season, minPa],
    queryFn: ({ signal }) =>
      api.get<StatTable & { season: number }>(`/research/statcast/${kind}`, { season, min_pa: minPa }, { signal }),
    enabled: season !== undefined,
    placeholderData: keepPreviousData,
  })

// ---------- Data store ----------

export interface DatasetStatus {
  source: string
  dataset: string
  files: number
  min_key: string | null
  max_key: string | null
  rows: number
  bytes: number
  last_updated: string | null
}

export interface DataStatus {
  datasets: DatasetStatus[]
  total_bytes: number
  total_files: number
  refreshable: string[]
}

export const useDataStatus = () =>
  useQuery({
    queryKey: ["data", "status"],
    queryFn: () => api.get<DataStatus>("/data/status"),
    staleTime: 30_000,
  })

export type JobStatus = "queued" | "running" | "done" | "error"

export interface JobResult {
  dataset: string
  season?: number | string | null
  status: string
  fetched?: boolean
  rows?: number
  seconds?: number
  error?: string
  [key: string]: unknown
}

export interface RefreshJob {
  id: number
  dataset: string
  seasons: string | null
  system: string | null
  status: JobStatus
  created: string
  started: string | null
  finished: string | null
  results: JobResult[]
  error: string | null
}

export const useJobs = () =>
  useQuery({
    queryKey: ["data", "jobs"],
    queryFn: () => api.get<{ jobs: RefreshJob[] }>("/data/jobs"),
    staleTime: 0,
    refetchInterval: (query) =>
      query.state.data?.jobs.some((j) => j.status === "queued" || j.status === "running") ? 2_000 : 15_000,
  })

export interface RefreshRequest {
  dataset: string
  seasons?: string | number | number[]
  system?: string
}

export function useRefresh() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: RefreshRequest) => api.post<RefreshJob>("/data/refresh", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["data", "jobs"] })
    },
  })
}

// ---------- Raw dataset browser ----------

export interface DatasetFile {
  key: string
  rows: number
  cols: number
  bytes: number
  updated: string
}

export interface DatasetPage {
  source: string
  dataset: string
  key: string
  keys: DatasetFile[]
  columns: ServerColumn[]
  total: number
  filtered: number
  page: number
  page_size: number
  rows: Record<string, unknown>[]
}

export interface DatasetQuery {
  key?: string
  q?: string
  filters?: Record<string, string>
  sort?: string
  desc?: boolean
  page: number
  pageSize: number
}

export const useDatasetRows = (source: string, dataset: string, query: DatasetQuery) =>
  useQuery({
    queryKey: ["data", "rows", source, dataset, query],
    queryFn: () =>
      api.get<DatasetPage>(`/data/datasets/${source}/${dataset}`, {
        key: query.key,
        q: query.q || undefined,
        filters: query.filters && Object.keys(query.filters).length ? JSON.stringify(query.filters) : undefined,
        sort: query.sort,
        desc: query.sort ? query.desc : undefined,
        page: query.page,
        page_size: query.pageSize,
      }),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })

export type ProjectionTable = StatTable & {
  kind: string; system: string; seasons: number[]
  source: "actual" | "projections"; refreshing: boolean
  valuation: { category_players: number; points_players: number; points_weights: Record<string, number> } | null
}

export const useLeaderboardProjections = (kind: string, system: string, season?: number) => {
  const [scale] = useStatScale()
  return useQuery({
    queryKey: ["research", "projections", kind, system, season, scale],
    queryFn: ({ signal }) => api.get<ProjectionTable>("/research/projections", { kind, system, season, scale }, { signal }),
    refetchInterval: (query) => query.state.data?.refreshing ? 2_000 : false,
  })

}

// ---------- Quant research ----------
export type QuantStudy = "breakout" | "regression"
export interface QuantAnalog {
  IDfg: number; Name: string; Season: number; WAR: number; next_WAR: number
  change: number; event: boolean; distance: number; closest_features: string[]
}
export type QuantCandidate = StatRow & {
  IDfg: number; Name: string; Team: string; Age: number | null; WAR: number
  score: number; neighbors: number; events: number; mean_change: number; mean_distance: number
  imputed_features: string[]; analogs: QuantAnalog[]
}
export interface QuantResults {
  study: QuantStudy; kind: "bat" | "pit"; base_season: number; target_season: number
  definition: string; model: string; neighbors_requested: number; features: string[]
  training_samples: number; training_events: number; base_rate: number | null
  training_outcome_through: number | null; available_seasons: number[]
  workload: string; minimum_workload: number; candidate_count: number
  rows: QuantCandidate[]; status: "ready" | "insufficient_history"; provisional: boolean
  limitations: string[]; cached_age: number
  validation: { outcome_season: number; training_samples: number; training_outcome_through: number
    samples: number; event_rate: number; brier: number; baseline_brier: number; top_count: number; top_event_rate: number }[]
}
export const useQuantStudy = (study: QuantStudy, kind: string, season?: number, neighbors = 30) =>
  useQuery({
    queryKey: ["research", "quant", study, kind, season, neighbors],
    queryFn: ({ signal }) => api.get<QuantResults>(`/research/quant/${study}`, { kind, season, neighbors }, { signal }),
    staleTime: 5 * 60_000,
  })

// ---------- Prospects ----------
export type ProspectView = "rankings" | "stats" | "values" | "reports"
export interface ProspectRow extends StatRow {
  prospect_id: string
  Name: string
  Team: string | null
  Pos: string | null
  Level: string | null
  FV: string | null
  ETA: string | null
  Risk: string | null
  report: string
  scouting_report?: string | null
  source_url: string
}
export interface ProspectTable extends TableResponse<ProspectRow> {
  season: number
  source_url: string
  updated_at: string | null
}
export const useProspects = (view: ProspectView, season: number | undefined, kind: "bat" | "pit") =>
  useQuery({
    queryKey: ["research", "prospects", view, season, kind],
    queryFn: ({ signal }) => api.get<ProspectTable>("/research/prospects", { view, season, kind }, { signal }),
  })

export interface ProspectProfileData {
  player: ProspectRow & { scouting_report: string | null; overall_rank: number | null; org_rank: number | null }
  season: number
  stats: { bat: StatTable; pit: StatTable }
  tools: { key: string; label: string; grades: string }[]
}
export const useProspectProfile = (id: string, season: number | undefined, saved = false, listId = "prospects") => useQuery({
  queryKey: ["research", saved ? "saved-prospect" : "prospect-profile", id, season, listId],
  queryFn: ({ signal }) => api.get<ProspectProfileData>(`/research/prospects/${saved ? "watchlist" : "players"}/${encodeURIComponent(id)}`, { season, list_id: listId }, { signal }),
})

export interface WatchedProspect extends ProspectRow {
  season: number
  saved_at: string
}
export interface ProspectWatchlist { rows: WatchedProspect[] }
const watchlistKey = ["research", "prospect-watchlist"]
export const useProspectWatchlist = (listId = "prospects") => useQuery({
  queryKey: [...watchlistKey, listId],
  queryFn: ({ signal }) => api.get<ProspectWatchlist>("/research/prospects/watchlist", { list_id: listId }, { signal }),
})
export function useSetProspectWatched(listId = "prospects") {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, season, watched }: { id: string; season: number; watched: boolean }) => watched
      ? api.put<ProspectWatchlist>(`/research/prospects/watchlist/${encodeURIComponent(id)}`, undefined, { params: { season, list_id: listId } })
      : api.delete<ProspectWatchlist>(`/research/prospects/watchlist/${encodeURIComponent(id)}`, { params: { list_id: listId } }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: watchlistKey })
      await client.invalidateQueries({ queryKey: ["research", "saved-prospect"] })
    },
  })
}

export interface PipelineReportData {
  provider: "mlb_pipeline"
  season: number
  status: "available" | "no_report" | "not_found" | "ambiguous"
  match_method: string | null
  source_url: string
  retrieved_at: Record<string, string | null>
  player: {
    mlbam_id: number; Name: string; Team: string | null; Pos: string | null
    ETA: string | null; overall_grade: number | null; overall_rank: number | null; org_rank: number | null
    grades: Record<string, number>; scouting_report: string | null; source_url: string
  } | null
}

export const usePipelineReport = (id: string, season: number, enabled = true, listId?: string) => useQuery({
  queryKey: ["research", "pipeline-report", id, season, listId],
  queryFn: ({ signal }) => api.get<PipelineReportData>(`/research/prospects/players/${encodeURIComponent(id)}/pipeline`, { season, list_id: listId }, { signal }),
  enabled,
  staleTime: 60 * 60_000,
  retry: false,
})

export const usePitchArsenal = (season: number | undefined, pitchType: string, minPitches: number) => useQuery({
  queryKey: ["research", "pitch-arsenal", season, pitchType, minPitches],
  queryFn: ({ signal }) => api.get<StatTable & { season: number; refreshing: boolean; pitch_types: { value: string; label: string }[] }>("/research/pitch-arsenal", { season, pitch_type: pitchType === "all" ? undefined : pitchType, min_pitches: minPitches }, { signal }),
  staleTime: 300_000,
  refetchInterval: query => query.state.data?.refreshing ? 2_000 : false,
})
