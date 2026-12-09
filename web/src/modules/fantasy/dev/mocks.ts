/**
 * DEV ONLY — tiny fixtures shaped like docs/API.md, used when the app runs with `?mock=1`
 * (see mockEnabled() in ../api.ts). Never imported in production builds.
 */
import { ApiError, type QueryParams } from "@/lib/api"
import type {
  AlertRow,
  AllRosters,
  AutoStartResult,
  AvailablePlayer,
  EmptySlot,
  League,
  MatchupScore,
  PlayerLookup,
  PlayerRow,
  RosterPlayer,
  StandingRow,
  TopAvailablePlayer,
  Transaction,
  Upgrade,
} from "../api"

/** Stable fake Yahoo player key from a name. */
const pk = (name: string) => `469.p.${[...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 100003, 7)}`

const LEAGUES: League[] = [
  { league_id: "48213", team_name: "Moonshot Mafia", name: "Yahoo Prize League 48213", scoring_method: "categories", num_teams: 12, draft_status: "postdraft", league_key: "469.l.48213" },
  { league_id: "77104", team_name: "Bullpen Bandits", name: "Sunday Sluggers", scoring_method: "points", num_teams: 10, draft_status: "postdraft", league_key: "469.l.77104" },
  { league_id: "90321", team_name: "Dinger Dynasty", name: "Roto Royale", scoring_method: "roto", num_teams: 12, draft_status: "postdraft", league_key: "469.l.90321" },
]

const p = (slot: string, name: string, team: string, positions: string, status = "", key = name): RosterPlayer => ({
  slot, name, team, positions, status, player_key: pk(key),
})

const ROSTER: RosterPlayer[] = [
  p("C", "Cal Raleigh", "SEA", "C"),
  p("1B", "Pete Alonso", "NYM", "1B"),
  p("2B", "Ketel Marte", "ARI", "2B", "DTD"),
  p("3B", "José Ramírez", "CLE", "3B"),
  p("SS", "Bobby Witt Jr.", "KC", "SS"),
  p("OF", "Aaron Judge", "NYY", "OF"),
  p("OF", "Corbin Carroll", "ARI", "OF"),
  p("OF", "Kyle Tucker", "CHC", "OF"),
  p("Util", "Shohei Ohtani", "LAD", "Util"),
  p("SP", "Tarik Skubal", "DET", "SP"),
  p("SP", "Paul Skenes", "PIT", "SP"),
  p("RP", "Emmanuel Clase", "CLE", "RP"),
  p("RP", "Mason Miller", "SD", "RP"),
  p("P", "Logan Webb", "SF", "SP"),
  p("BN", "Jackson Merrill", "SD", "OF"),
  p("BN", "Hunter Brown", "HOU", "SP"),
  p("BN", "Bryan Woo", "SEA", "SP"),
  p("BN", "Matt McLain", "CIN", "2B,SS"),
  p("IL", "Spencer Strider", "ATL", "SP", ""),
  p("IL", "Yordan Alvarez", "HOU", "Util", "IL10"),
]

const OPP_ROSTER: RosterPlayer[] = [
  p("C", "William Contreras", "MIL", "C"),
  p("1B", "Vladimir Guerrero Jr.", "TOR", "1B"),
  p("2B", "Jazz Chisholm Jr.", "NYY", "2B,3B"),
  p("SS", "Gunnar Henderson", "BAL", "SS"),
  p("OF", "Juan Soto", "NYM", "OF"),
  p("OF", "Julio Rodríguez", "SEA", "OF", "DTD"),
  p("SP", "Garrett Crochet", "BOS", "SP"),
  p("SP", "Zack Wheeler", "PHI", "SP", "IL15"),
  p("RP", "Edwin Díaz", "LAD", "RP"),
  p("BN", "Riley Greene", "DET", "OF"),
]

const SLOTS = ["C", "1B", "2B", "3B", "SS", "OF_1", "OF_2", "OF_3", "Util", "SP_1", "SP_2", "RP_1", "RP_2", "P_1", "BN_1", "BN_2", "BN_3", "IL_1"]
const fill = (names: (string | null)[]) => Object.fromEntries(SLOTS.map((s, i) => [s, names[i] ?? null]))
const ALL_ROSTERS: AllRosters = {
  slots: SLOTS,
  teams: {
    "Moonshot Mafia": fill(["Cal Raleigh", "Pete Alonso", "Ketel Marte", "José Ramírez", "Bobby Witt Jr.", "Aaron Judge", "Corbin Carroll", "Kyle Tucker", "Shohei Ohtani", "Tarik Skubal", "Paul Skenes", "Emmanuel Clase", "Mason Miller", "Logan Webb", "Jackson Merrill", "Hunter Brown", null, "Yordan Alvarez"]),
    "Bullpen Bandits": fill(["Will Smith", "Freddie Freeman", "Ketel Marte", "Manny Machado", "Elly De La Cruz", "Aaron Judge", "Fernando Tatis Jr.", "Kyle Tucker", "Kyle Schwarber", "Tarik Skubal", "Cole Ragans", "Josh Hader", "Devin Williams", "Hunter Brown", "Wyatt Langford", "Bryan Woo", "Brice Turang", null]),
    "Dinger Dynasty": fill(["Cal Raleigh", "Matt Olson", "Ozzie Albies", "Austin Riley", "Francisco Lindor", "Aaron Judge", "Kyle Tucker", "James Wood", "Shohei Ohtani", "Paul Skenes", "Logan Gilbert", "Raisel Iglesias", "Andrés Muñoz", null, "Pete Crow-Armstrong", "Jacob Misiorowski", "Nico Hoerner", "Spencer Strider"]),
  },
}

const alert = (league: League, name: string, mlb_team: string, positions: string, slot: string, status = ""): AlertRow => ({
  league: league.name, my_team: league.team_name, name, mlb_team, positions, slot, status, player_key: pk(name),
})
const [L1, L2, L3] = LEAGUES

const ALERTS: Record<string, AlertRow[]> = {
  "il-candidates": [alert(L1, "Yordan Alvarez", "HOU", "Util", "BN", "IL10"), alert(L2, "Wyatt Langford", "TEX", "OF", "BN", "IL15")],
  "dtd-candidates": [alert(L1, "Ketel Marte", "ARI", "2B", "2B", "DTD")],
  "il-overflow": [alert(L1, "Spencer Strider", "ATL", "SP", "IL")],
  "benched-starters": [
    { ...alert(L1, "Hunter Brown", "HOU", "SP", "BN"), probable: true },
    { ...alert(L3, "Jacob Misiorowski", "MIL", "SP", "BN"), probable: true },
  ],
  "lineup-scratches": [alert(L2, "Kyle Schwarber", "PHI", "Util", "Util"), alert(L3, "James Wood", "WSH", "OF", "OF")],
}

const EMPTY_SLOTS: EmptySlot[] = [
  { league: L1.name, league_id: L1.league_id, my_team: L1.team_name, slot: "BN", empty_count: 1, filled: 3, expected: 4 },
  { league: L3.name, league_id: L3.league_id, my_team: L3.team_name, slot: "P", empty_count: 1, filled: 1, expected: 2 },
]

const top = (league: League, type: "batter" | "pitcher", rank: number, name: string, team: string, positions: string, pct: number, stats: Record<string, number>): TopAvailablePlayer => ({
  league: league.name, my_team: league.team_name, type, rank, name, team, positions, status: "", pct_owned: pct, player_key: pk(name), ...stats,
})
const TOP_AVAILABLE: TopAvailablePlayer[] = [
  top(L1, "batter", 1, "Jordan Westburg", "BAL", "2B,3B", 62, { PA: 402, HR: 15, R: 51, RBI: 49, SB: 3, AVG: 0.262, proj_PA: 140, proj_HR: 5, proj_R: 18, proj_RBI: 17, proj_SB: 1, proj_AVG: 0.255 }),
  top(L1, "pitcher", 2, "Shane Baz", "TB", "SP", 48, { IP: 128.1, W: 8, SV: 0, SO: 131, ERA: 3.86, WHIP: 1.21, proj_IP: 44, proj_W: 3, proj_SO: 46, proj_ERA: 3.95, proj_WHIP: 1.22 }),
  top(L2, "batter", 1, "Colt Keith", "DET", "1B,2B", 35, { PA: 455, HR: 13, R: 55, RBI: 50, SB: 4, AVG: 0.255, proj_PA: 150, proj_HR: 4, proj_AVG: 0.259 }),
  top(L3, "pitcher", 1, "Kyle Finnegan", "DET", "RP", 71, { IP: 52, W: 2, SV: 24, SO: 55, ERA: 2.95, WHIP: 1.12, proj_IP: 20, proj_SV: 8, proj_ERA: 3.6 }),
  top(L3, "batter", 2, "Isaac Paredes", "HOU", "1B,3B", 23, { PA: 380, HR: 17, R: 44, RBI: 52, SB: 1, AVG: 0.241, proj_PA: 130, proj_HR: 5, proj_AVG: 0.247 }),
]

const UPGRADES: Upgrade[] = [
  { league: L1.name, my_team: L1.team_name, available: "Jordan Westburg", avail_curr_score: 1.42, avail_proj_score: 0.88, avail_pct_owned: 62, rostered: "Matt McLain", rostered_curr_score: 0.31, rostered_proj_score: 0.52, rostered_slot: "BN", curr_improvement: 1.11, proj_improvement: 0.36 },
  { league: L3.name, my_team: L3.team_name, available: "Kyle Finnegan", avail_curr_score: 2.05, avail_proj_score: 1.1, avail_pct_owned: 71, rostered: "Andrés Muñoz", rostered_curr_score: 1.62, rostered_proj_score: 1.3, rostered_slot: "RP", curr_improvement: 0.43, proj_improvement: -0.2 },
  { league: L2.name, my_team: L2.team_name, available: "Colt Keith", avail_curr_score: 0.9, avail_proj_score: 0.74, avail_pct_owned: 35, rostered: "Brice Turang", rostered_curr_score: 0.5, rostered_proj_score: 0.41, rostered_slot: "BN", curr_improvement: 0.4, proj_improvement: 0.33 },
]

const cat = (id: string, name: string, mine: string, theirs: string, winning: "me" | "them" | "tie"): MatchupScore["stats"][number] => ({
  stat_id: id, name, sort_order: 1, mine, theirs, winning,
})
const MATCHUPS: MatchupScore[] = [
  {
    league: L1.name, league_id: L1.league_id, my_team: L1.team_name, scoring_method: "categories", week: 24, opponent: "Rally Caps",
    start: "2026-09-14", end: "2026-09-20", status: "midevent", my_points: "6", opp_points: "3",
    stats: [
      cat("7", "R", "38", "31", "me"), cat("12", "HR", "11", "9", "me"), cat("13", "RBI", "35", "36", "them"),
      cat("16", "SB", "4", "4", "tie"), cat("3", "AVG", ".271", ".249", "me"), cat("28", "W", "3", "4", "them"),
      cat("32", "SV", "4", "2", "me"), cat("42", "K", "61", "55", "me"), cat("26", "ERA", "3.12", "3.88", "me"),
      cat("27", "WHIP", "1.24", "1.09", "them"),
    ],
  },
  {
    league: L2.name, league_id: L2.league_id, my_team: L2.team_name, scoring_method: "points", week: 24, opponent: "Hot Corner Heroes",
    start: "2026-09-14", end: "2026-09-20", status: "midevent", my_points: "312.40", opp_points: "348.10", stats: [],
  },
  {
    league: L3.name, league_id: L3.league_id, my_team: L3.team_name, scoring_method: "categories", week: 24, opponent: "Can of Corn",
    start: "2026-09-14", end: "2026-09-20", status: "midevent", my_points: "5", opp_points: "5",
    stats: [
      cat("7", "R", "29", "33", "them"), cat("12", "HR", "10", "7", "me"), cat("13", "RBI", "30", "30", "tie"),
      cat("16", "SB", "6", "2", "me"), cat("3", "AVG", ".244", ".262", "them"), cat("28", "W", "4", "2", "me"),
      cat("32", "SV", "1", "3", "them"), cat("42", "K", "70", "58", "me"), cat("26", "ERA", "4.01", "3.55", "them"),
      cat("27", "WHIP", "1.18", "1.18", "tie"),
    ],
  },
]

const standings = (me: string): StandingRow[] =>
  ["Rally Caps", me, "Can of Corn", "Hot Corner Heroes", "Golden Sombreros", "Bat Flip Bros", "Squeeze Play", "Walk-Off Wonders"].map(
    (team, i) => {
      const wins = 92 - i * 6 + (i % 2)
      const losses = 50 + i * 6
      return { rank: i + 1, team, wins, losses, ties: i % 3, pct: wins / (wins + losses), gb: i ? (i * 6).toFixed(1) : "-" }
    },
  )

const avail = (name: string, team: string, positions: string, pct: number, projections: Record<string, number>, status = ""): AvailablePlayer => ({
  name, team, positions, status, player_key: pk(name), pct_owned: pct, is_pitcher: "IP" in projections, projections,
})
const AVAILABLE: AvailablePlayer[] = [
  avail("Jordan Westburg", "BAL", "2B,3B", 62, { PA: 140, HR: 5, RBI: 17, R: 18, SB: 1, AVG: 0.255, OBP: 0.315, SLG: 0.43, OPS: 0.745, "wRC+": 108 }),
  avail("Colt Keith", "DET", "1B,2B", 35, { PA: 150, HR: 4, RBI: 16, R: 17, SB: 1, AVG: 0.259, OBP: 0.322, SLG: 0.41, OPS: 0.732, "wRC+": 103 }),
  avail("Isaac Paredes", "HOU", "1B,3B", 23, { PA: 130, HR: 5, RBI: 18, R: 15, SB: 0, AVG: 0.247, OBP: 0.34, SLG: 0.42, OPS: 0.76, "wRC+": 112 }, "DTD"),
  avail("Shane Baz", "TB", "SP", 48, { IP: 44, W: 3, SV: 0, HLD: 0, SO: 46, ERA: 3.95, WHIP: 1.22, "K/9": 9.4 }),
  avail("Kyle Finnegan", "DET", "RP", 71, { IP: 20, W: 1, SV: 8, HLD: 2, SO: 21, ERA: 3.6, WHIP: 1.2, "K/9": 9.5 }),
  avail("Nolan Schanuel", "LAA", "1B", 12, {}),
]

const TRANSACTIONS: Transaction[] = [
  {
    transaction_key: "469.l.48213.w.c.1", type: "waiver", status: "pending", team_name: "Moonshot Mafia", date: "2026-09-17",
    faab_bid: "14", waiver_priority: 3,
    adds: [{ name: "Jordan Westburg", team: "BAL", positions: "2B,3B" }],
    drops: [{ name: "Matt McLain", team: "CIN", positions: "2B,SS" }],
  },
  {
    transaction_key: "469.l.48213.pt.2", type: "pending_trade", status: "proposed", team_name: "Rally Caps", date: "2026-09-16",
    faab_bid: null, waiver_priority: null,
    adds: [{ name: "Garrett Crochet", team: "BOS", positions: "SP" }],
    drops: [{ name: "Paul Skenes", team: "PIT", positions: "SP" }],
  },
]

const PLAYERS: PlayerRow[] = [
  ...ROSTER, ...OPP_ROSTER, ...AVAILABLE,
].map(({ name, team, positions, status, player_key }) => ({ name, team, positions, status, player_key, headshot_url: "" }))

function lookup(q: string): PlayerLookup {
  const player = PLAYERS.find((x) => x.name.toLowerCase().includes(q.toLowerCase())) ?? PLAYERS[4]
  const pitcher = /SP|RP/.test(player.positions)
  const bat = (s: number, pa: number, hr: number, avg: number) => ({ G: Math.round(pa / 4.3), PA: pa, AB: pa - 60, H: Math.round((pa - 60) * avg), HR: hr, RBI: hr * 3, R: hr * 3 + 8, SB: s, AVG: avg, OBP: avg + 0.065, SLG: avg + 0.21, OPS: 2 * avg + 0.275, "wRC+": 120 + hr, WAR: hr / 6, "BB%": 0.081, "K%": 0.172, EV: 91.2, "Barrel%": 0.112, "HardHit%": 0.47 })
  const pit = (w: number, ip: number, era: number) => ({ G: 30, GS: 30, IP: ip, W: w, L: 6, SV: 0, HLD: 0, SO: Math.round(ip * 1.1), BB: 40, ERA: era, WHIP: 1.05 + era / 20, FIP: era + 0.2, xERA: era + 0.1, "K/9": 9.9, "BB/9": 2.1, "HR/9": 0.9 })
  const line = pitcher ? pit : bat
  return {
    player,
    is_pitcher: pitcher,
    fg_id: 25764,
    pct_owned: 99,
    availability: LEAGUES.map((l, i) => ({
      league_id: l.league_id, league_name: l.name, my_team: l.team_name,
      avail_status: (["mine", "owned", "waivers"] as const)[i], label: ["Moonshot Mafia", "Rally Caps", "Waivers (Thu)"][i], available: i === 2,
    })),
    current_stats: pitcher ? pit(12, 171.1, 2.81) : line(31, 640, 29, 0.297),
    historical_stats: [2025, 2024, 2023].map((season, i) => ({ season, stats: pitcher ? pit(14 - i, 180 - i * 10, 3 + i * 0.2) : bat(30 - i * 4, 680 - i * 20, 32 - i * 3, 0.3 - i * 0.012) })),
    projections_by_system: Object.fromEntries(
      ["steamer", "atc", "zips", "thebatx"].map((s, i) => [s, pitcher ? pit(4 - (i % 2), 40 + i, 3.2 + i * 0.1) : bat(5 + i, 120 + i * 5, 5 + i, 0.28 + i * 0.004)]),
    ),
    composite_projection: pitcher ? pit(3, 41.5, 3.35) : bat(6, 128, 6, 0.286),
  }
}

const AUTO_START: AutoStartResult[] = [
  { date: "2026-09-17", league: L1.name, my_team: L1.team_name, started: "Hunter Brown", started_from: "BN", benched: "Logan Webb", benched_from: "P", status: "ok", error: null },
  { date: "2026-09-17", league: L3.name, my_team: L3.team_name, started: "Jacob Misiorowski", started_from: "BN", benched: null, benched_from: null, status: "ok", error: null },
  { date: "2026-09-19", league: L1.name, my_team: L1.team_name, started: "Bryan Woo", started_from: "BN", benched: "Paul Skenes", benched_from: "SP", status: "ok", error: null },
  { date: "2026-09-18", league: L2.name, my_team: L2.team_name, started: "Cole Ragans", started_from: "BN", benched: "Hunter Brown", benched_from: "P", status: "error", error: "Roster is locked for this date" },
]

const delay = <T>(v: T, ms = 250): Promise<T> => new Promise((r) => setTimeout(() => r(structuredClone(v)), ms))
const cached = <T extends object>(v: T) => ({ ...v, cached_age: 42 })

export function mockGet(path: string, params: QueryParams = {}): Promise<unknown> {
  let m: RegExpMatchArray | null
  if (path === "/fantasy/leagues") return delay(cached({ leagues: LEAGUES }))
  if ((m = path.match(/^\/fantasy\/dashboard\/([\w-]+)$/))) {
    const name = m[1]
    if (name in ALERTS) return delay(cached({ candidates: ALERTS[name] }))
    if (name === "empty-slots") return delay(cached({ empty_slots: EMPTY_SLOTS }))
    if (name === "rosters") return delay(cached({ rosters: ALL_ROSTERS }))
    if (name === "top-available") return delay(cached({ players: TOP_AVAILABLE.map((x) => ({ ...x, PA: undefined, IP: undefined })) }))
    if (name === "top-available-with-stats") return delay(cached({ players: TOP_AVAILABLE }), 700)
    if (name === "upgrades") return delay(cached({ upgrades: UPGRADES }), 600)
    if (name === "matchup-scores") return delay(cached({ matchups: MATCHUPS }))
  }
  if ((m = path.match(/^\/fantasy\/leagues\/(\w+)\/([\w-]+)$/))) {
    const league = LEAGUES.find((l) => l.league_id === m![1]) ?? L1
    const mu = MATCHUPS.find((x) => x.league_id === league.league_id)
    switch (m[2]) {
      case "roster":
        return delay(cached({ roster: ROSTER }))
      case "opponent-roster":
        return delay(cached({ roster: OPP_ROSTER }))
      case "matchup":
        return delay(cached({ matchup: mu ? { week: mu.week, start: mu.start, end: mu.end, you: league.team_name, opponent: mu.opponent, opponent_key: "469.l.t.4" } : {} }))
      case "standings":
        return delay(cached({ standings: standings(league.team_name) }))
      case "transactions":
        return delay(cached({ transactions: league === L1 ? TRANSACTIONS : [] }))
      case "available-with-projections": {
        const pos = params.position as string | undefined
        const rows = pos ? AVAILABLE.filter((a) => a.positions.split(",").includes(pos)) : AVAILABLE
        return delay(cached({ players: params.mode === "fa" ? rows.slice(1) : rows }))
      }
      case "search": {
        const q = String(params.q ?? "").toLowerCase()
        return delay({ players: PLAYERS.filter((x) => x.name.toLowerCase().includes(q)).slice(0, 8) })
      }
    }
  }
  if (path === "/fantasy/players/autocomplete") {
    const q = String(params.q ?? "").toLowerCase()
    return delay({ players: PLAYERS.filter((x) => x.name.toLowerCase().includes(q)).slice(0, 10) }, 150)
  }
  if (path === "/fantasy/players/lookup") return delay(lookup(String(params.q ?? "")), 500)
  return Promise.reject(new ApiError(404, `No mock for ${path}`))
}

export function mockPost(path: string, body: unknown): Promise<unknown> {
  if (path.endsWith("/auto-start-pitchers")) return delay({ results: AUTO_START, total: 18 }, 1500)
  const b = (body ?? {}) as Record<string, string>
  const action = path.split("/").pop()
  const message =
    action === "swap" ? `Swapped ${b.player1} ↔ ${b.player2}` :
    action === "add" ? `Added ${b.player}${b.drop ? `, dropped ${b.drop}` : ""}` :
    action === "move" ? `Moved ${b.player} to ${b.position}` :
    `${action?.[0].toUpperCase()}${action?.slice(1)} ${b.player}: done (mock)`
  return delay({ success: true, message }, 800)
}
