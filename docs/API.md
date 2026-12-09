# bball API

FastAPI app in `api/` (`uvicorn api.main:app --port 8020`). Every route is under `/api`. Interactive
docs: `/docs` (Swagger) and `/openapi.json`. CORS allows `http://localhost:5173`/`5180` and the same ports on `127.0.0.1`.

| Area | Prefix | Data source | Needs Yahoo |
|---|---|---|---|
| Research | `/api/research` | local `data/` store (fetches FanGraphs / Savant / MLB on a miss) | no |
| Draft | `/api/fantasy/draft` | store + FanGraphs projections | no |
| Fantasy | `/api/fantasy` | Yahoo Fantasy API (+ store for stats/projections) | yes |
| Data | `/api/data` | store manifest, background refresh | no |

## Conventions

### Table response (shared shape)

Most research and draft endpoints return a table:

```json
{
  "columns": [{"key": "HR", "label": "HR", "format": "int"}, ...],
  "rows": [{"IDfg": 1011327, "mlbam_id": 121578, "Name": "Babe Ruth", "HR": 60.0, ...}, ...],
  "cached_age": 12.3,          // only on cached (Yahoo-backed) tables
  "...": "endpoint metadata such as season, group, min_pa"
}
```

- `columns` is the ordered list to display. Only columns present in the data are listed.
- `rows` also carry **id fields that are not in `columns`**: `IDfg` + `mlbam_id` (player tables),
  `teamid` (team tables), `mlbam_id` (Statcast tables), `team_id`/`league`/`division`/`division_rank` (standings).
  Use them for links and grouping. `IDfg` is the FanGraphs id used by `/research/players/{id}`.
- `format` tells the frontend how to render a number:

| format | meaning | render |
|---|---|---|
| `int` | count (may arrive as float, e.g. projected `HR: 43.6`) | round to integer |
| `rate` | batting-average style ratio | 3 decimals, drop leading zero (`.285`) |
| `pct` | **fraction 0–1** (`BB%: 0.1108`) | ×100, 1 decimal, `%` (`11.1%`) |
| `dec1` | 1 decimal | `95.8`, IP `208.2` (FanGraphs IP notation: .1 = ⅓) |
| `dec2` | 2 decimals | `3.45` |
| `str` | text | as-is |

- Floats in table rows are rounded to 4 decimals. `NaN`/`inf` → `null`. Dates → ISO strings.
- Savant percentages (0–100 upstream) are rescaled to fractions, so `pct` always means 0–1.

### Errors

All errors are JSON with an `error` string (and `detail`, FastAPI-style):

| status | when | body |
|---|---|---|
| 404 | unknown player / job | `{"error": "No player with id 99999999", "detail": "..."}` |
| 422 | bad params (season out of range, unknown group/system) | `{"error": "kind: Input should be 'batting' or 'pitching'", "detail": [...]}` |
| 503 | Yahoo not configured / auth failed | `{"error": "Yahoo credentials not configured — place yahoo_oauth.json in secrets/", "detail": "..."}` |
| 500 | anything else | `{"error": "KeyError: '...'"}` |

Fantasy **actions** (POST add/drop/…) instead return `500 {"success": false, "message": "<reason>"}` on failure.

### Caching

Yahoo-backed reads are held in an in-memory TTL cache and include `cached_age` (seconds since fetch,
`0.0` for a fresh fetch). Pass `?refresh=true` to bypass. TTLs: leagues 600s, roster 60s, matchup/opponent
300s, standings 300s, waivers/FA/available 120s, transactions 60s, dashboard rosters/IL/DTD/benched/scratches 120s,
empty slots 300s, top-available 300s, top-available-with-stats 600s, upgrades 600s, matchup scores 300s, ADP 600s.
Actions invalidate that league's roster/waiver caches and the cross-league alert caches.

Research/draft data is cached on disk by `BaseballData` (completed seasons are permanent; the current season
re-fetches after 12h). The first request for an unstored season can take several seconds.
Player leaderboards return saved seasons immediately and refresh stale snapshots in the background.
Concurrent requests share one download per dataset/season within the API process. Responses with
`refreshing: true` should be polled until the refreshed snapshot arrives; the web app polls every 2s.
If a background refresh fails, saved stats remain available and automatic retries pause for 60s.

---

## Health

### `GET /api/health`
```json
{"status": "ok", "season": 2026, "yahoo_configured": false}
```
Use `yahoo_configured` to hide/disable fantasy UI.

---

## Research — `/api/research`

### `GET /seasons`
```json
{"first": 1871, "last": 2026, "default": 2026, "current": 2026, "statcast_first": 2015}
```
`default` is what endpoints use when `season` is omitted (current season from April, else last season).

### `GET /players/search?q=&limit=10`
`q` ≥ 2 chars, every word must match (accent-insensitive). Most recent players first. Source: Chadwick register.
```json
{"players": [{"id": 19755, "mlbam_id": 660271, "name": "Shohei Ohtani",
              "first_season": 2018, "last_season": 2026, "years": "2018-2026"}]}
```
`id` (FanGraphs IDfg) may be `null` for players FanGraphs doesn't know. No team field (known gap).

### `GET /players/{id}?system=steamer`
`id` = FanGraphs IDfg (MLBAM id also accepted). `system` = projection system for the `projections` block.
404 if unknown. Example (`/players/19755`, trimmed):
```json
{
  "name": "Shohei Ohtani",
  "ids": {"mlbam_id": 660271, "IDfg": 19755, "bbref_id": "ohtansh01", "retro_id": "ohtas001"},
  "bio": {"position": "TWP", "bats": "L", "throws": "R", "birth_date": "1994-07-05", "birth_country": "Japan",
          "height": "6' 4\"", "weight": 210, "debut": "2018-03-29", "last_played": null, "active": true, ...},
  "career": {
    "batting":  {"seasons": 9, "G": 1172.0, "PA": 4947.0, "HR": 310.0, "R": 797.0, "RBI": 750.0, "SB": 176.0, "WAR": 39.6, ...},
    "pitching": {"seasons": 7, "G": 114.0, "GS": 114.0, "IP": 612.7, "W": 47.0, "SO": 765.0, "WAR": 16.6, ...}
  },
  "batting": {   // table, one row per season, ascending
    "columns": [{"key": "Season", "format": "int", ...}, {"key": "Team"}, {"key": "Age"}, {"key": "G"}, {"key": "PA"},
                "HR R RBI SB BB% K% ISO BABIP AVG OBP SLG wOBA wRC+ WAR"],
    "rows": [{"IDfg": 19755, "mlbam_id": 660271, "Season": 2018, "Team": "LAA", "Age": 23.0, "G": 114.0, "PA": 367.0, ...}, ...]
  },
  "pitching": {  // table: Season Team Age W L SV G GS IP K/9 BB/9 HR/9 BABIP LOB% GB% ERA FIP xFIP WAR
    "rows": [{"Season": 2018, "Team": "LAA", "W": 4.0, "L": 2.0, "IP": 51.2, ...}, {"Season": 2020, ...}, ...]
  },
  "statcast_batting": {   // table (2015+): Season team pa bip ba est_ba slg est_slg woba est_woba avg_hit_speed ...
    "rows": [{"Season": 2018, "team": "LAA", "pa": 366, ...}, ...]
  },
  "statcast_pitching": {  // table: Season pa ... era xera avg_hit_speed ev95percent brl_percent ff_avg_speed ff_avg_spin ...
    "rows": [{"Season": 2026, "pa": 340, "ba": 0.18, "est_ba": 0.201, "era": 1.79, "xera": 2.74, "ff_avg_speed": 98.1, ...}]
  },
  "projections": {
    "system": "steamer",
    "bat": {"columns": [...], "rows": [{"Team": "LAD", "G": 142.27, "PA": 658.176, "HR": 43.5998, "AVG": 0.2753, "wRC+": 158.413, "WAR": 5.3038}]},
    "pit": {"columns": [...], "rows": [{"Team": "LAD", "GS": 22.68, "IP": 116.914, "ERA": 3.4598, "WHIP": 1.1506, ...}]}
  }
}
```
Pure hitters get `pitching.rows: []` (and vice versa); `projections.*.rows` is `[]` when not projected.
First call for a player may take ~10–20s (fetches all his Statcast seasons); later calls are fast.

### `GET /projections?kind=bat|pit&system=atc&season=2025`
Top 500 players and all available projected stats for a provider, selected by descending WAR (or PA/IP).
Research returns provider stats only, with `valuation: null`; calculated fantasy scores and score components are excluded.
Omit `season` for projections; supply it for actual FanGraphs season results with identical top-500 selection. Actual results use season snapshots (including background refresh for stale current-season stats), and retain integer count formatting. `source` is `actual` or `projections`; `refreshing` indicates a pending snapshot update.
Returns the shared table shape plus `kind`, `system`, and `seasons` (source-reported years).
Season years come from the rows or the FanGraphs projection page title saved with the same snapshot. Legacy snapshots refresh once to capture this metadata. An empty `seasons` array means no source year could be verified; the calendar year is not substituted.
Identity fields ride along in rows, while provider IDs and URLs are excluded from displayed columns.
Projected counts retain decimal precision. Unsupported kinds or systems return 422.


### `GET /leaderboards/{batting|pitching}?season=&group=standard&min_pa=|min_ip=&limit=`
FanGraphs player leaderboards, 1871+. Sorted by WAR desc.

- `group` ∈ `standard | advanced | batted_ball | plate_discipline | statcast | value`
- Default qualification: batting `min_pa = round(3.1 × team games)`, pitching `min_ip = team games`
  (team games ≈ max G by any batter that season — works mid-season and for 154-game years). Pass `min_pa=0` for everyone.
- Response metadata: `season`, `group`, `refreshing`, and `min_pa` or `min_ip` (the threshold applied).
- Rows include `WAR` when available even if the group does not display a WAR column, for overview summaries.

Columns per group (after `Name`, `Team`):

| group | batting | pitching |
|---|---|---|
| standard | Age G PA AB H 1B 2B 3B HR R RBI BB SO HBP SB CS AVG OBP SLG OPS | Age W L ERA G GS CG ShO SV HLD BS IP TBF H R ER HR BB HBP SO WHIP |
| advanced | PA BB% K% BB/K AVG OBP SLG OPS ISO BABIP Spd wOBA wRC wRAA wRC+ BsR Off Def WAR | IP K/9 BB/9 K/BB HR/9 K% BB% K-BB% AVG WHIP BABIP LOB% ERA- FIP- xFIP- ERA FIP xFIP SIERA |
| batted_ball | PA GB/FB LD% GB% FB% IFFB% HR/FB Pull% Cent% Oppo% Soft% Med% Hard% | IP + same |
| plate_discipline | PA O-Swing% Z-Swing% Swing% O-Contact% Z-Contact% Contact% Zone% F-Strike% SwStr% CStr% C+SwStr% | IP + same |
| statcast | PA Events EV EV90 maxEV LA Barrels Barrel% HardHit HardHit% xAVG xSLG xwOBA wOBA Bat Speed | IP Events EV EV90 maxEV LA Barrels Barrel% HardHit HardHit% ERA xERA FBv Stuff+ Location+ Pitching+ |
| value | PA Bat BsR Fld Pos Lg Rep RAR WAR $ WPA RE24 Clutch | IP RA9-W LOB-W BIP-W RAR WAR $ WPA RE24 Clutch |

Older seasons simply omit columns FanGraphs doesn't have (e.g. no Statcast before 2015).

Example `/leaderboards/batting?season=1927` (trimmed):
```json
{"columns": [{"key": "Name", "label": "Name", "format": "str"}, {"key": "Team", "label": "Team", "format": "str"},
             {"key": "Age", "label": "Age", "format": "int"}, {"key": "G", "label": "G", "format": "int"},
             {"key": "PA", "label": "PA", "format": "int"}, "..."],
 "rows": [{"IDfg": 1011327, "mlbam_id": 121578, "Name": "Babe Ruth", "Team": "NYY", "Age": 32.0, "G": 151.0, "PA": 691.0,
           "HR": 60.0, "AVG": 0.3556, "OBP": 0.486, "SLG": 0.7722, "OPS": 1.2582, ...},
          {"IDfg": 1004598, "mlbam_id": 114680, "Name": "Lou Gehrig", "Team": "NYY", ...}, "..."],
 "season": 1927, "group": "standard", "min_pa": 480}
```
Example `/leaderboards/pitching?season=2024&group=advanced`:
```json
{"columns": [{"key": "Name", ...}, {"key": "Team", ...}, {"key": "IP", "label": "IP", "format": "dec1"},
             {"key": "K/9", "label": "K/9", "format": "dec2"}, "..."],
 "rows": [{"IDfg": 10603, "mlbam_id": 519242, "Name": "Chris Sale", "Team": "ATL", "IP": 177.2, "K/9": 11.3977, "BB/9": 1.9756, ...}, "..."],
 "season": 2024, "group": "advanced", "min_ip": 162}
```

### `GET /teams?season=&kind=batting|pitching&group=standard`
Team leaderboards; same groups/columns as above minus `Name`, `G`, `Age`. Rows carry `teamid`. Sorted by WAR.
```json
{"columns": [{"key": "Team", ...}, {"key": "W", ...}, {"key": "L", ...}, {"key": "ERA", "format": "dec2"}, "..."],
 "rows": [{"teamid": 16, "Team": "ATL", "W": 89.0, "L": 73.0, "ERA": 3.4857, "GS": 162.0, ...}, "..."],
 "season": 2024, "kind": "pitching", "group": "standard"}
```

### `GET /statcast/{batting|pitching}?season=&min_pa=0`
Baseball Savant boards merged on MLBAM id (2015+), sorted by PA. Rows carry `mlbam_id` (no IDfg).

- batting: Name Team PA BIP AVG xBA SLG xSLG wOBA xwOBA EV maxEV HardHit% LA SweetSpot% Barrels Barrel% Brl/PA% Sprint Bat Speed Swing Len SqUp/Sw% Blast/Sw% Whiff%
- pitching: Name PA BIP AVG xBA SLG xSLG wOBA xwOBA ERA xERA EV HardHit% Barrel% SweetSpot% FF Velo FF Spin SI Velo SL Spin ST Spin CU Spin CH Spin

Column keys are Savant's (`est_ba`, `avg_hit_speed`, `brl_percent`, …); use `label` for display.
```json
{"columns": [{"key": "Name", ...}, {"key": "team", "label": "Team", "format": "str"}, {"key": "pa", "label": "PA", "format": "int"},
             {"key": "bip", "label": "BIP", "format": "int"}, {"key": "ba", "label": "AVG", "format": "rate"}, "..."],
 "rows": [{"mlbam_id": 680776, "Name": "Jarren Duran", "team": "BOS", "pa": 735, "bip": 515, "ba": 0.285, "est_ba": 0.267,
           "avg_hit_speed": 90.8, "ev95percent": 0.439, "brl_percent": 0.093, "sprint_speed": 29.6, ...}, "..."],
 "season": 2024}
```

### `GET /standings?season=`
MLB regular-season standings (1901+), sorted by league, division, division rank. Group rows on `league`/`division`.
```json
{"columns": [{"key": "team", "label": "Team", "format": "str"}, {"key": "abbrev", "label": "Abbr"}, {"key": "W"}, {"key": "L"},
             {"key": "pct", "label": "Pct", "format": "rate"}, "GB WCGB RS RA run_diff(Diff) clinched"],
 "rows": [{"team_id": 114, "league": "American League", "division": "American League Central", "division_rank": 1,
           "team": "Cleveland Guardians", "abbrev": "CLE", "W": 92, "L": 69, "pct": 0.571, "GB": "-", "WCGB": "-",
           "RS": 708, "RA": 621, "run_diff": 87, "clinched": "y"}, "..."],
 "season": 2024}
```

---

## Draft — `/api/fantasy/draft`

### `GET /systems`
```json
{"systems": [{"key": "steamer", "label": "Steamer", "preseason_only": false},
             {"key": "steamerr", "label": "Steamer (RoS)", "preseason_only": false},
             {"key": "zips", ...}, {"key": "zipr", "label": "ZiPS (RoS)", "preseason_only": true}, {"key": "atc", ...},
             {"key": "thebat", ...}, {"key": "thebatx", ...}, {"key": "fangraphs", "label": "Depth Charts", "preseason_only": true}],
 "scoring_types": ["categories", "roto", "points"],
 "scoring": {"roto": {"batting": ["R", "HR", "RBI", "SB", "AVG"], "pitching": ["W", "SV", "SO", "ERA", "WHIP"]},
             "points": {"batting": {"1B": 2.6, "2B": 5.2, ...}, "pitching": {"W": 8.0, "Outs": 1.0, "ER": -3.0, ...}}, ...}}
```
`preseason_only` systems may fail (500) once the season is over.

### `GET /leaderboard?kind=bat|pit&system=atc&season=2025`

Fantasy Projections and Draft use `/api/fantasy/draft/leaderboard`, without requiring Yahoo credentials.
It shares Research's provider data, season metadata, top-500 selection and `scale` display options,
then adds fantasy valuations. Omit `season` for projections or supply it for actual season scores.
Actual-season points are labeled “Points total”.

Both hitter and pitcher datasets include percentile values and z-scores simultaneously.
`h2h_zscore` and `roto_zscore` sum sample-standardized category contributions;
`points_zscore` standardizes the weighted points total. `*_z_rank` ranks these values descending,
while `*_rank` ranks the percentile values. Constant/singleton z-score pools return zero;
missing records remain null. Components use `z_*` and `points_z_*` columns.
Pitchers use W, SV, SO, ERA and WHIP; lower rates are better. Roto weights rate impact by innings.
Actual innings use baseball outs notation; projection innings remain fractional.

Batting projections include settings-free `h2h_value`, `roto_value`, and `points_value` (0–100).
H2H averages the R, HR, RBI, SB and raw AVG percentiles. Roto averages R, HR, RBI, SB and
AVG-impact percentiles, where impact = (AVG − pool's AB-weighted AVG) × AB. The category
pool contains only top-500 provider hitters with complete category inputs and positive PA/AB.
Points value ranks the weighted `projected_points` total in a separate pool with complete
points inputs and positive PA, also restricted to the same top 500. The app's fixed weights are 1B=2.6, 2B=5.2, 3B=7.8, HR=10.4,
R=1.9, RBI=1.9, BB=2.6, SB=4.2, HBP=2.6. Missing singles can be derived from H−2B−3B−HR.
Per-field columns are `percentile_R/HR/RBI/SB/AVG` and `percentile_AVG_impact`.
`points_percentile_1B/2B/3B/HR/R/RBI/BB/SB/HBP` expose each raw points input’s percentile within the complete points pool. These are display diagnostics; Points value still ranks the weighted total. The leaderboard’s “Show score component percentiles” setting reveals these and the category percentiles across table views.
`h2h_rank`, `roto_rank`, and `points_rank` rank each value descending within the selected pool: 1 is best, ties share competition ranks (1, 1, 3), and missing values remain unranked.
Percentile = 100 × (average rank − 1)/(pool size − 1); ties share ranks and singleton or
all-equal pools score 50. Missing inputs stay null. `valuation` reports `category_players`,
`points_players`, and `points_weights`. No auction values or league settings are used.
These are comparison scores, not matchup win probabilities.




The former `/rankings`, `/projections`, `/targets`, `/adp`, and `/value` draft endpoints are removed.
ATC is the default provider. Named orders are persisted in the application's DataStore at
`fantasy/draft_orders/saves.pkl` under the configured data root. Saves are grouped by player type,
provider and source season; switching the value method does not replace an order. The GUI supports
load, update, save as new, rename and delete. Existing browser orders remain working copies until
explicitly saved to the server, then their legacy local-storage entry is removed.

### Named draft orders

- `GET /saves?context=...` returns `{saves: [...]}` for the current dataset, newest updated first.
- `POST /saves` with `{name, context, order: [player_id, ...]}` creates a named version (201).
- `PUT /saves/{uuid}` with `{name, revision, order?}` updates it; omit `order` to rename only.
- `DELETE /saves/{uuid}?revision=N` deletes a saved version (204).

Each save includes `id`, `name`, `context`, `order`, `created_at`, `updated_at`, and `revision`.
Names are trimmed, limited to 100 characters, and unique within a context (case-insensitive).
Orders contain 1–2000 unique player IDs. Stale revisions and duplicate names return 409; unknown
save IDs return 404; invalid input returns 422. Writes use a locked read/modify/write transaction
and the DataStore's atomic pickle replacement. Saves are shared by clients of this server and
require no Yahoo credentials.

---

## Fantasy — `/api/fantasy` *(all require Yahoo; 503 without credentials)*

Ported from the old backend (`/api/leagues`, `/api/dashboard/*`, `/api/players/*` → now under `/api/fantasy`).
Response wrapper keys are unchanged from the old API. All reads accept `?refresh=true` and return `cached_age`.

Common row shapes:
- **Roster row**: `{slot, name, team, positions, status, player_key}` (`status` e.g. `""`, `"DTD"`, `"IL10"`).
- **Alert row**: `{league, my_team, name, mlb_team, positions, status, slot, player_key}`.
- **Player row**: `{name, team, positions, status, player_key}`.

### Leagues
| Route | Response |
|---|---|
| `GET /leagues` | `{leagues: [{league_id, team_name, name, scoring_method ('categories'\|'points'\|'roto'), num_teams, draft_status, league_key}], cached_age}` |

### Dashboard (all leagues)
| Route | Params | Response |
|---|---|---|
| `GET /dashboard/rosters` | | `{rosters: {teams: {<team_name>: {<slot_label>: player_name\|null}}, slots: ["C","1B",...,"OF_1","OF_2",...,"BN_1",...]}, cached_age}` |
| `GET /dashboard/il-candidates` | | `{candidates: [alert row], cached_age}` — injured but not in an IL slot |
| `GET /dashboard/dtd-candidates` | | `{candidates: [alert row], cached_age}` — DTD in an active slot |
| `GET /dashboard/il-overflow` | | `{candidates: [alert row], cached_age}` — healthy but in IL/NA slot |
| `GET /dashboard/benched-starters` | | `{candidates: [alert row + probable: true], cached_age}` — benched SP who is today's probable |
| `GET /dashboard/lineup-scratches` | | `{candidates: [alert row without status], cached_age}` — active batter confirmed not starting |
| `GET /dashboard/top-available` | `n` 1–20 (5) | `{players: [{league, my_team, type ('batter'\|'pitcher'), rank, name, team, positions, status, pct_owned, player_key}], cached_age}` |
| `GET /dashboard/top-available-with-stats` | `n` | as above + current `PA HR RBI R SB AVG` / `IP W SV SO ERA WHIP` and `proj_*` versions (ATC) |
| `GET /dashboard/empty-slots` | | `{empty_slots: [{league, league_id, my_team, slot, empty_count, filled, expected}], cached_age}` |
| `GET /dashboard/matchup-scores` | | `{matchups: [{league, league_id, my_team, scoring_method, week, opponent, start, end, status, my_points, opp_points, stats: [{stat_id, name, sort_order, mine, theirs, winning}]}], cached_age}` |
| `GET /dashboard/upgrades` | `n`, `proj_system` (steamerr) | `{upgrades: [{league, my_team, available, avail_curr_score, avail_proj_score, avail_pct_owned, rostered, rostered_curr_score, rostered_proj_score, rostered_slot, curr_improvement, proj_improvement}], cached_age}` |
| `POST /dashboard/auto-start-pitchers` | `days` 1–14 (6) | `{results: [{date, league, my_team, started, started_from, benched, benched_from, status ('ok'\|'error'), error}], total}` |

### Per league — `/leagues/{league_id}/…`
| Route | Params | Response |
|---|---|---|
| `GET /roster` | | `{roster: [roster row], cached_age}` |
| `GET /matchup` | | `{matchup: {week, start, end, you, opponent, opponent_key} \| {}, cached_age}` |
| `GET /opponent-roster` | | `{roster: [roster row], cached_age}` |
| `GET /standings` | | `{standings: [{rank, team, wins, losses, ties, pct, gb}], cached_age}` |
| `GET /waivers` | `position`, `count` 1–500 (50) | `{players: [player row], cached_age}` |
| `GET /free-agents` | `position`, `count` | `{players: [player row], cached_age}` |
| `GET /search` | `q` (≥2) | `{players: [player row + headshot_url]}` (not cached) |
| `GET /available-with-projections` | `mode` waivers\|fa, `position`, `proj_system` (steamer), `count` 1–200 | `{players: [player row + pct_owned, is_pitcher, projections: {PA,HR,RBI,R,SB,AVG,OBP,SLG,OPS,wRC+} or {IP,W,SV,HLD,SO,ERA,WHIP,K/9} or {}], cached_age}` |
| `GET /transactions` | | `{transactions: [{transaction_key, type, status, team_name, date, faab_bid, waiver_priority, adds: [{name, team, positions, player_key}], drops: [...]}], cached_age}` |
| `GET /adp` | `n` 1–500 (300) | `{players: [{rank, name, team, positions, adp, avg_round, pct_drafted}], cached_age}` |

Actions (JSON body; run in a worker thread, Playwright for add/drop/lineup, REST POST for trade).
Success: `{success: true, message}`; failure: `500 {success: false, message}`.

| Route | Body | message |
|---|---|---|
| `POST /add` | `{player, drop?, faab?}` | `"Added X, dropped Y"` |
| `POST /drop` | `{player}` | `"Dropped X"` |
| `POST /trade` | `{give: [..], receive: [..], team}` | `"Trade proposal sent to T"` |
| `POST /move` | `{player, position, date?}` | `"Moved X to POS"` |
| `POST /bench` | `{player}` | `"Benched X"` |
| `POST /start` | `{player}` | `"Started X"` |
| `POST /il` | `{player}` | `"Moved X to IL"` |
| `POST /swap` | `{player1, player2}` | `"Swapped A ↔ B"` |

### Players (cross-league)
| Route | Params | Response |
|---|---|---|
| `GET /players/autocomplete` | `q` (≥1) | `{players: [player row + headshot_url]}` (≤10) |
| `GET /players/lookup` | `q` (≥2) | `{player: {...}, is_pitcher, fg_id, pct_owned, availability: [{league_id, league_name, my_team, avail_status ('mine'\|'owned'\|'waivers'\|'fa'\|'unknown'), label, available}], current_stats: {stat: value}, historical_stats: [{season, stats}], projections_by_system: {system: {stat: value}}, composite_projection: {stat: value}}`; 404 if not found |

---

## Data — `/api/data`

### `GET /status`
Store manifest summarized per (source, dataset). Keys are seasons, dates (`statcast/pitches`), or names (`all`, `steamer_bat`).
```json
{"datasets": [{"source": "bref", "dataset": "batting", "files": 1, "min_key": "2024", "max_key": "2024", "rows": 654,
               "bytes": 179916, "last_updated": "2026-10-06T04:41:33.244938"},
              {"source": "chadwick", "dataset": "register", "files": 1, "min_key": "all", "max_key": "all", "rows": 26138,
               "bytes": 3021350, "last_updated": "2026-10-06T04:41:38.132939"}, "..."],
 "total_bytes": 1220398050, "total_files": 500,
 "refreshable": ["batting", "pitching", "team_batting", "...", "statcast_batting", "statcast_pitching", "fielding", "projections"]}
```

### `POST /refresh` → 202
Body `{dataset, seasons?, system?}`. `dataset` is one of `refreshable`; `seasons` is `2024`, `"2020-2024"` or `[2022, 2024]`
(default current season); `system` only for `projections` (default: every in-season system). Force re-fetches in a
background task (1s pause between fetches). Returns the job:
```json
{"id": 1, "dataset": "standings", "seasons": "2023-2024", "system": null, "status": "queued",
 "created": "2026-10-06T04:56:55.011067", "started": null, "finished": null, "results": [], "error": null}
```

### `GET /jobs` / `GET /jobs/{id}`
Recent jobs (newest first, last 50, in memory — lost on restart). `status`: `queued | running | done | error`.
```json
{"jobs": [{"id": 1, "dataset": "standings", "seasons": "2023-2024", "status": "done",
           "started": "2026-10-06T04:56:55.012418", "finished": "2026-10-06T04:56:57.124682",
           "results": [{"dataset": "standings", "season": 2023, "status": "ok", "fetched": true, "rows": 30, "seconds": 0.1},
                       {"dataset": "standings", "season": 2024, "status": "ok", "fetched": true, "rows": 30, "seconds": 0.0}],
           "error": null}]}
```

### Quant research: `GET /api/research/quant/{study}`

`study` is `breakout` or `regression`; `kind=bat|pit`, optional `season` (base year),
and `neighbors=10..100` (default 30). Omitting the base year selects the latest stored
completed season. The target is the following year. Missing stored seasons return
404 without starting a remote historical download. Current seasons remain provisional
until November 15. Data begins in 2002; 2020 and its adjacent transitions are excluded.

The model is a standardized, distance-weighted k-nearest-neighbor classifier implemented
with NumPy. Training examples include events and non-events. A breakout starts below
3 WAR and gains at least 2 WAR to reach 3+; regression starts at 3+ and loses at least 2.
Each base and outcome season must have 200 PA (batters) or 50 IP (pitchers); base inputs
require at least eight observed features. These are conditional performance studies,
not injury/retirement or lost-playing-time predictions. Missing following seasons are
excluded, never assigned zero WAR. Median imputation and scaling are fit only on
training rows. Candidates cannot use their own prior seasons as neighbors.

The response includes ranked candidates, similarity scores, neighbor counts, weighted
WAR changes, five closest historical seasons (with actual next-year outcomes), imputed
feature names, training counts, and three recent walk-forward validation folds. Folds
report Brier error versus a training-event-rate baseline and top-20 event rates. All
training outcomes precede the predicted season. Scores are uncalibrated. Historical
source corrections mean this is not an archived point-in-time backtest. Results cache
for one hour, keyed by settings and source file modification times.

### Research comparison UI

`/research/compare?players=27475,15640&mode=season&season=2026&kind=bat`
compares up to five players using shared player-profile queries. `mode` also supports
`career` and `projections`; `system` chooses the projection source, and `reference`
chooses the player used for deltas. Search supports keyboard selection and excludes
already selected players. Missing data stays unavailable. Career AVG/OBP/SLG/OPS and
pitching rates derive from totals rather than averaging seasons. Offense/Defense
are FanGraphs run components, exposed on both profiles and comparisons, not oWAR/dWAR.
Metric definitions and comparison direction live in `components/comparison.ts`.

### Collectables

`GET /api/collectables/search` accepts `mode=live` (the default and only source), `q` (up to 100 characters), `buying=auction|fixed`, `min_price`, `max_price`, `grader=PSA|SGC|BGS`, `grade`, `sort=best|price|-price|ending|newest`, and `limit` (1–100, default 50). Returns `{mode, rows, fetched_at}`. Live access uses server-side eBay credentials; unavailable access returns 503 and upstream failures return 502. The former Overview page and fictional fixtures have been removed. Opening Collectables removes saved sample watchlist snapshots and Queue estimates from browser storage, preserving live data. `/collectables` redirects to Prospects.

### Collectables Cards watchlist searches

`POST /api/collectables/queue/scan` accepts `q` (required, 1–100 characters),
`mode` (`live` only), optional USD `expected_value` and
`max_price`, and `min_discount` (0–100 percent, default 20). Returns matching
`rows`, `fetched_at`, `mode`, `limit`, and `possibly_truncated`. Each row includes
`delivered_price`, `discount_pct`, `deal`, and `auction_candidate`. Deal scoring
requires known shipping and USD prices, meets every provided pricing target,
and excludes taxes. Without a pricing target, matches are shown without deals.
Live searches paginate through the available eBay result window (up to 10,000
listings per query); prices above the target remain visible.

The Cards watchlist at `/collectables/watchlist?list=cards` saves up to 20 card types in this browser,
with query, optional personal fair value, and condition (`query`, `ungraded`, or
`PSA 1` through `PSA 10`, whole-number grades only). In query mode a PSA grade in
the text is recognized; otherwise ungraded is used. The same condition filters
apply to searches and comparables. Paused state is preserved. The web view uses
a fixed 20% discount threshold and no maximum-price filter. It combines and
deduplicates listings, provides manual scans, and optionally rescans every five
minutes while open. Alerts appear in the page, not as background notifications.
The retired `/collectables/queue` page redirects to Cards. Existing saved entries
use the same browser storage key, retaining searches, estimates and paused states.

`POST /api/collectables/queue/value` accepts the same query, condition and mode.
It estimates the median of at least three unique USD comparables of the selected
condition, excluding lots. Recent sold prices (excluding shipping) are preferred;
when fewer than three usable sales are accessible, it falls back to active
fixed-price asks plus known shipping. Asking estimates are not confirmed sale
values. The response contains `value` (null if unavailable), `source`, `count`,
`condition`, `currency`, `estimated_at`, `status`, and an explanatory `note`.
Sample mode never contacts eBay. Automatic estimates are stored separately from
personal fair value, with live snapshots. Editing the query or
condition invalidates saved estimates. Scan now refreshes estimates; otherwise
estimates load on opening the page with a one-hour query-cache freshness period.
Personal fair value takes precedence for deal scoring; an available automatic
estimate is used when no personal value is entered.

### Prospect card wording and year filter

`GET /api/collectables/prospect-cards` returns FanGraphs players ranked 1–100,
including pitchers, with a `first_bowman_year` where sourced. `GET
/api/collectables/prospect-cards/{prospect_id}?season=2026` searches eBay for the
player's Bowman autograph refractors, then applies only these checks:

- “1st Bowman” or “Bowman 1st” in the title (also “first” and intervening
  Chrome/Draft product words). An unrelated “1st round”, “1st edition”, or isolated
  “1st” is insufficient.
- A known listing year must match the player's expected 1st Bowman year.

The title supplies the year; only missing/ambiguous title years trigger an item
lookup for Season, Year Manufactured or Set. Missing metadata or an unavailable
lookup **does not hide** the listing: it remains visible with `year_verified=false`.
There are no card-number, autograph authentication, factory-auto, set-family,
condition, lot, redemption, aftermarket-signature or seller-Features gates.
Autograph/refractor selection remains in the eBay query.

Responses include `rows`, `expected_year`, `player`, `season`, `fetched_at`,
`possibly_truncated`, and `review_summary`. Summary counts are unique candidates,
passed, rejected, unverified (a subset of passed), and unavailable year lookups.
Each row's `review` includes `expected_year`, `listing_year`, `year_verified`,
`evidence`, `sources`, and `method`. Rejected rows are not returned.

Year references are versioned in `bball/collectables/first_bowman_years.json`, keyed
by FanGraphs prospect ID to avoid namesake collisions (for example Luis Peña).
The 2026-11-09 reference snapshot covers 97 of its 100 players; River Ryan, Dorian
Soto and Michael Forret have unresolved years, recorded as null. Their listings
remain eligible under the wording check and display an unverified year.

Sources are linked per player: explicit 1st Bowman checklists from Breaker
Toolbox, supplemented by player references and independently checked exceptions.
Use the actual **1st Bowman card year**, not a later first autograph year: Walcott
is 2023, Hope 2024, and Early 2023. Preserve the source URL and checked date when
updating a reference. Do not use draft year, earliest eBay listing, or another
player with the same name. Future unlisted prospects default to an unverified
year until a sourced reference is added. These are deterministic title/year
checks, not visual verification or authentication.

### Offseason baseball

- `GET /api/research/offseason/leagues`: supported league metadata and provider season IDs (one-hour cache).
- `GET /api/research/offseason/games?league_id=131&day=2026-11-09`: date scoreboard (25-second cache).
- `GET /api/research/offseason/stats?league_id=131&season=2026&group=hitting&game_type=R`: full paginated league player totals; `group=hitting|pitching`, `game_type=R|P` (60-second cache).
- `GET /api/research/offseason/games/{game_id}`: individual game batting/pitching lines (25-second cache).
- `GET /api/research/offseason/prospects?season=2026`: eligible FanGraphs board names and profile IDs for explicitly labeled, unique name matches.

The Research → Offseason view polls scores/box scores every 30 seconds and totals every 60 seconds while open. It covers LIDOM, LMP, LVBP, LBPRC, AFL, ABL, LMB and the Caribbean Series. Winter season IDs follow MLB StatsAPI metadata, so January does not force a new calendar-year season. Missing coverage is shown as empty data; upstream failures return 502, not fabricated stats. Name matches do not establish prospect eligibility and unmatched players are not classified as veterans.

### /499 active-listing medians

Prospect scans now exclude case-insensitive `in person` wording (including
hyphenated `in-person`) in listing titles and in descriptions when retrieved.
No additional autograph or card-number gates are added.

After a successful scan, the API identifies exact `/499`, `out of 499`, or
`numbered to 499` wording among accepted listings. It calculates the median of
positive finite USD item prices, once per unique eBay listing ID, across all
grades and buying formats. Shipping and tax are excluded. Auctions contribute
their current bid; fixed-price listings contribute their asking price. This is
**not a completed-sale median**. Missing prices and non-USD listings do not enter
the calculation. A successful scan with no eligible prices stores a null median
and zero count; failed searches do not overwrite an earlier snapshot.

`median_499` in the scan response contains `median`, `count`, `matched_count`,
`auction_count`, `unverified_year_count`, `currency`, `as_of`, `source`, `basis`,
and `possibly_truncated`. The rows have an `is_499` badge flag. Latest snapshots
are stored per prospect ID and board season in
`data/collectables/prospect_prices/medians.sqlite3` using atomic SQLite upserts.
The player-list endpoint also returns saved `median_499` values. Ranking rows
include `bowman_499_median`, `bowman_499_count`, and `bowman_499_as_of`; the ranking
view reads the stored snapshots without making eBay requests. Scans invalidate
the rankings query so navigation shows the latest values.

The card view starts with the /499-only display filter selected; users can uncheck
it to inspect other refractors. It does not change the scan or stored calculation.
Player sections start collapsed and retain the user’s expansion choice during scans.

`GET /api/collectables/prospect-cards/{prospect_id}/history` returns chronological
`rows` across board seasons, with the snapshot fields above plus `season`. It
reads stored observations even after a player leaves the top 100. Successful
scans append a point keyed by player, season and UTC collection timestamp;
repeated writes of the same point are idempotent. Failed searches add no point;
successful scans with no priced matches store a null median (a chart gap).
Existing latest snapshots are migrated into history without inventing older data.

The Top 100 player's expanded section includes a Price history dialog. The
`baseball-prospect-prices.timer` collects the current board daily at 06:00 UTC;
manual scans also collect points. The oneshot service runs
`deploy/collect-prospect-prices.py`, continues after individual failures, and
logs successes/failures to journald. Inspect with
`journalctl -u baseball-prospect-prices.service` or run a collection with
`sudo systemctl start baseball-prospect-prices.service`. History is kept in the
same SQLite database and should be included in data backups.

Autograph selection: scans require an auto/autograph title word (including
Autographed), rejecting explicit Non-Auto/No Autograph wording. The eBay query
also includes autograph alternatives. Median snapshots record
`selection_version: auto-title-v1`. Latest-price reads and chart history exclude
older unversioned observations, which remain archived in SQLite. History
responses include `legacy_observations` to explain the excluded points.

The prospect-card player list includes FanGraphs `FV`, preserving grades such as
`45+`. The Collectables Prospects → Price scatter view uses saved autograph-only
medians without initiating eBay searches. Users can switch the horizontal axis
between overall rank and FV and exclude pitchers. Missing prices (and missing
FV in FV mode) are omitted; hover details include sample count and collection time.

Grade split (`auto-grade-v2`): each `median_499` snapshot now contains `raw` and
`psa10` groups, each with `median`, `count`, `auction_count`, and
`unverified_year_count`. There is no combined `median`. `count` is the total
eligible count across the two groups; `excluded_grade_count` counts priced /499
listings with another/uncertain grade. A PSA 10 card grade is required for `psa10`;
PSA 9 with Auto 10 or PSA/DNA autograph grades do not qualify. Raw listings have
no grading evidence; graded/ambiguous cards are never treated as raw merely
because their numerical grade is missing. Conflicting ungraded/PSA 10 claims
are excluded. Listings remain visible even when excluded from price calculations.

Older combined observations remain archived and are excluded from the two new
series. Fresh scans collect both groups together. Rankings expose
`bowman_499_raw_median`, `bowman_499_raw_count`, `bowman_499_psa10_median`,
`bowman_499_psa10_count`, and `bowman_499_as_of`. History charts show both groups;
scatter plots select `grade=raw` (default) or `grade=psa10`.

Title matching is case-insensitive and order-independent: separate whole words
for `1st`/`first`, `Bowman`, and `auto`/`autos`/`autograph`/`autographs`/`autographed`
may appear anywhere in the title. They do not need to form an adjacent phrase.
Player identity and year checks still apply, as do existing non-auto and in-person
exclusions. The eBay query includes the same autograph alternatives.

## Prospect Auction 45+

`GET /api/collectables/prospect-auctions` lists all active prospects with FV >=45
(including 45+, unranked players, and pitchers), with `season`, `source_url`, and
`rows`. It does not use the overall/organization rank limits of the price scan.
`GET /api/collectables/prospect-auctions/{prospect_id}?season=YYYY&hours=24` scans that
player's 1st Bowman autos using the shared title/year review. The eBay query
requests auctions ending within the selected window (2, 6, 12, 24, or 48 hours; default 24); the server independently excludes
fixed-price listings, missing/invalid end times, ended auctions, and auctions
at or beyond the selected window. Results are sorted soonest first. All parallels
and card grades are included. This scan does not write /499 median snapshots.

The `/collectables/prospect-auctions` page starts scans on request, shows results
incrementally, supports stop/retry, reports per-player failures, and hides expired
auctions as the countdown advances. Bids are scan-time values.

The Prospect Auction 45+ ending-window dropdown offers 2, 6, 12, 24 hours and 2 days (48 hours), defaulting to 24. It is locked during a scan; changing it clears prior results so a new scan uses the selected window throughout.

### MLB Pipeline prospect reports

`GET /api/research/prospects/players/{prospect_id}/pipeline?season=2026`
returns a separate MLB Pipeline report for a FanGraphs prospect ID. Optional `list_id`
resolves the player and season from a saved watchlist snapshot instead of the current
FanGraphs board. No Yahoo connection is required.

The response includes `provider: "mlb_pipeline"`, `season`, `status` (`available`,
`no_report`, `not_found`, or `ambiguous`), `match_method`, `retrieved_at` by board,
`source_url`, and a nullable `player`. The player contains `mlbam_id`, name/team/position,
`overall_rank`, `org_rank`, `ETA`, `overall_grade`, `grades` (named 20–80 projected
scouting grades), `scouting_report` (plain text), and a season-specific source URL.
MLB grades are independent of FanGraphs FV and its present/future tool grades.

Public MLB Top 100 and organization Top 30 pages are cached in
`mlb/pipeline/{season}_{board}.pkl` for 12 hours. Reports must explicitly match the
requested season; international/draft reports and other seasons are not substituted.
Matching uses MLB IDs (including an existing Chadwick crosswalk), otherwise exact
normalized name plus birth date or organization. Ambiguous matches are not displayed.
Provider failures return 502 when no usable match is available; stale cached boards
remain usable, with their original retrieval timestamps. FanGraphs reads and card scans
do not depend on this endpoint.

`GET /api/research/prospects/pipeline-grades?season=2026` returns compact grade metadata
for the FanGraphs board, keyed by prospect ID in `rows`. Optional `list_id` uses saved
watchlist snapshots and their seasons. Each row has `status` (`available`, `not_found`,
`ambiguous`, or `unavailable`) and nullable `player` containing MLB ID, overall grade,
tool grades, ranks and ETA. Each required MLB board is fetched once per batch; a failed
board does not discard other available matches.

Research tables, profiles, watchlists, collectables cards, report dialogs and query
scatter views share a remembered FanGraphs / MLB Pipeline grade-source selection.
MLB displays projected grades only, with missing values shown as dashes and no
FanGraphs fallback. Query membership continues to use the stated FanGraphs criteria.
Report dialogs fetch MLB report text only when opened with MLB selected.

### Pitching coverage

`GET /api/research/leaderboards/pitching` also accepts `group=velocity` (FanGraphs
average pitch speeds) and `group=pitch_quality` (overall and pitch-specific Stuff+,
Location+ and Pitching+). These groups use the existing innings qualification and
stat-scale controls. Batting requests for these groups return 422.

`GET /api/research/pitch-arsenal?season=2026&pitch_type=FF&min_pitches=100`
returns one row per MLB pitcher and pitch code, with pitch usage/count, velocity
(mph), spin (rpm), whiff/K/put-away percentages, run value, and observed/expected
contact results. `pitch_type` is optional; minimum pitches applies to each arsenal
row. Percentages are serialized as fractions. Velocity and spin are left-joined by
MLB ID and pitch code; missing measurements remain null. `pitch_types` lists the
season’s available codes/labels, independent of the filters. Seasons start in 2015.
Existing cached Savant season snapshots are served while stale data refreshes in
the background; `refreshing` enables UI polling. No pitch-by-pitch download is required.

Research → Leaderboards → Pitching provides Velocity, Pitch quality and Pitch arsenal
groups. Arsenal has usage/velocity, whiffs/run value, contact allowed and all-stat
views. The separate Statcast pitching table/profile now includes all collected
pitch-type velocity and spin columns.
