# Architecture

Home of all baseball research, fantasy management, draft prep, and the local data store.
Three layers: **`bball`** (Python library), **`api`** (FastAPI), **`web`** (React SPA).

```
baseball/
├── bball/                      # Python library — all domain logic, no web code
│   ├── config.py               # paths (DATA_DIR, SECRETS_DIR), CURRENT_SEASON, HTTP UA
│   ├── storage.py              # DataStore — .pkl store under data/
│   ├── http.py                 # shared requests.Session (UA, retries, polite rate limit)
│   ├── data.py                 # BaseballData — the single public entry point for stats
│   ├── cli.py / __main__.py    # `python -m bball ...` (fetch, backfill, status)
│   ├── retrievers/             # one module per source; return raw-ish DataFrames, no caching
│   │   ├── fangraphs.py        # leaderboards (bat/pit/team, 1871+), projections
│   │   ├── savant.py           # Statcast leaderboards (2015+): EV, expected, sprint, arsenal, bat tracking, OAA, framing
│   │   ├── statcast.py         # pitch-level Statcast, chunked by date
│   │   ├── bref.py             # Baseball-Reference (standings, bref batting/pitching)
│   │   ├── mlb.py              # MLB StatsAPI (teams, rosters, schedule, probables, people, transactions)
│   │   └── chadwick.py         # player ID register (fangraphs/mlbam/bbref/retro)
│   ├── research/               # analytics built on BaseballData (player profiles, wOBA weights, RE24)
│   ├── fantasy/
│   │   ├── scoring.py          # z-score categories/roto + points scoring, YAHOO_SCORING
│   │   ├── draft.py            # projection rankings, ADP vs value, power/speed targets
│   │   └── yahoo/              # auth.py (OAuth/Playwright), client.py (Yahoo class), leagues.py (cross-league analysis)
│   └── collectables/           # ebay.py (read-only eBay Buy API client), cards.py (title parsing, valuation)
├── api/                        # FastAPI app: main.py, cache.py, serializers.py, routers/{research,fantasy,draft,data}.py
├── web/                        # Vite + React + TS + Tailwind + shadcn/ui SPA
├── data/                       # .pkl store (gitignored)
├── secrets/                    # yahoo_oauth.json, yahoo_browser_state.json (gitignored)
├── deploy/systemd/             # service unit files
└── tests/
```

## Data store

`data/<source>/<dataset>/<key>.pkl`, e.g. `data/fangraphs/batting/2024.pkl`, `data/savant/expected_batting/2024.pkl`.
`DataStore.manifest()` lists every file with rows/cols/bytes/updated.

Freshness: completed seasons are immutable once stored; the current season is re-fetched when older than a TTL (default 12h).

## BaseballData (bball.data)

The one class consumers use. Every method reads through the store, fetches on a miss/stale, and accepts
`seasons` as an int, an iterable, or a `"start-end"` string.

| Method | Source | History |
|---|---|---|
| `batting(seasons)` / `pitching(seasons)` | FanGraphs player-season (~475 / ~540 cols) | 1871+ |
| `team_batting(seasons)` / `team_pitching(seasons)` | FanGraphs team-season | 1871+ |
| `projections(kind, system)` | FanGraphs projections | current |
| `statcast_batting(season)` / `statcast_pitching(season)` | Savant leaderboards, merged on mlbam id | 2015+ |
| `fielding(season)` | Savant OAA, catcher framing | 2016+ |
| `pitches(start, end)` | Statcast pitch-level | 2015+ |
| `player_ids()` | Chadwick register | all |
| `standings(season)` / `schedule(season)` / `rosters(season)` | MLB StatsAPI | 1901+ |
| `player(query)` | profile: ids, bio, career batting + pitching | all |
| `backfill(start, end, datasets)` | bulk fill the store | |

Join keys: FanGraphs `playerid` (`IDfg`) and MLBAM id (`xMLBAMID` in FanGraphs, `player_id` in Savant). The Chadwick register links the two.

## API

All routes live under `/api`: `/api/research/*`, `/api/fantasy/*`, `/api/fantasy/draft/*`, `/api/data/*`. The backend runs on :8020.

## Web

The landing page links to three modules: **Research**, **Fantasy** (league management + draft prep) and **Collectables** (placeholder).
`vite preview` serves it on :5180 and proxies `/api` to :8020.
