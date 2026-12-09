# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Working Style

- Ask for clarification when uncertain — do not assume.
- Plan before writing code. Think through the task, form a plan, then act.
- Write high quality, concise, readable code. No need to account for every edge case.
- Always verify after completing a task — confirm the action meets the objective.
- After every piece of user feedback, update `lessons.md` with the pattern to prevent repeat mistakes.
- Use subagents liberally to keep the context window clean.
- Always test and verify your work: run `pytest`, `npm run build`, and check the running site.
- No Jupyter notebooks — all analysis surfaces through the website.

## Project Overview

**Abner**: home of all baseball research, fantasy management, draft prep and the local data store.
Part of the Michael Sands portfolio at `sandsmichael.com`; public research is intended for `sandsmichael.com/abner/research`. See `/home/ubuntu/code/accession/portfolio/README.md` for current DNS/TLS status and independent static deployment. Preserve nginx's public research/private account boundary: this app does not yet authenticate public visitors, and local Yahoo credentials must never be exposed through an unrestricted public API proxy.
See `docs/ARCHITECTURE.md` for the full layout and `docs/API.md` for the HTTP contract.

| Layer | Path | What |
|---|---|---|
| Library | `bball/` | Data retrieval + `.pkl` store, research analytics, fantasy/Yahoo logic |
| API | `api/` | FastAPI, thin routers over `bball` — `/api/{research,fantasy,fantasy/draft,data}` |
| Web | `web/` | Vite + React 19 + TS + Tailwind v4 + shadcn/ui + TanStack Query/Table + Recharts |

Web modules: **Research**, **Fantasy** (leagues + draft), **Collectables** (placeholder).

## Environment

```bash
~/envs/baseball-env/bin/python        # Python 3.14 venv, `pip install -e .[dev]` (no conda on this box)
~/envs/baseball-env/bin/pytest        # network tests skipped by default (-m network to run)
cd web && npm run build               # tsc + vite build; npm run lint (oxlint)
python -m bball status                # data store summary
python -m bball fetch batting --seasons 2020-2024
python -m bball backfill --start 1871 --datasets batting,pitching,team_batting,team_pitching
```

## Running services (EC2, always on)

| Unit | Port | Notes |
|---|---|---|
| `baseball-api` | 8020 | `uvicorn api.main:app` |
| `baseball-web` | 5180 | `npm run preview`, proxies `/api` → 8020. Rebuild (`npm run build`) then restart after web changes |

Unit files live in `deploy/systemd/` (copy to `/etc/systemd/system/`). Viewed from the Mac via SSH port forwarding (`-L 5180:localhost:5180`).
Other services on this box (accession: 5173, 8000, 8011, 3000) — never kill processes with broad `pkill` patterns.

## Data layer (`bball`)

- `BaseballData` (`bball/data.py`) is the single entry point; every method reads through `DataStore` (`data/<source>/<dataset>/<key>.pkl`) and fetches on a miss.
- `seasons` accepts an int, an iterable or `"2020-2024"`. Current-season data is re-fetched after `BBALL_STALE_HOURS` (12h); a season is final after Nov 15.
- Normalized keys: FanGraphs `IDfg` (int) + `mlbam_id` (Int64), `Name`, `Team`, `Season`; Savant `mlbam_id`, `Season`. The Chadwick register (`player_ids()`) links the ids.

### Source gotchas
- pybaseball FanGraphs scrapers return 403 — use the FanGraphs JSON API (`retrievers/fangraphs.py`).
- FanGraphs blocks browser User-Agents (Cloudflare) — use `config.USER_AGENT`. It also rate-limits (~40 req/min → 5 min ban); `http.py` spaces requests 4s apart.
- FanGraphs projections: `fangraphs` (Depth Charts) and `zipr` are preseason-only (500 when unpublished).
- pybaseball Lahman is broken (skip); bref `schedule_and_record` is broken (use MLB StatsAPI).
- Savant history: most boards 2015+, OAA 2016+, arsenal 2017+, bat tracking 2023+. Pitch-level ≈0.8GB/season — not backfilled by default.

## Fantasy (`bball/fantasy`)

- `scoring.py` (z-score categories/roto, points; `YAHOO_SCORING`), `draft.py` (rankings, ADP value, targets), `players.py` (Yahoo ↔ FanGraphs matching).
- `yahoo/auth.py` (OAuth/PKCE + Playwright login), `client.py` (`Yahoo` per-league class, `YahooSession`), `leagues.py` (cross-league analysis), `parsing.py`.
- Credentials: `secrets/yahoo_oauth.json`, `secrets/yahoo_browser_state.json`, `.env` at the repo root. Without them `/api/fantasy/*` returns 503 and `/api/health` reports `yahoo_configured: false`.

### Yahoo gotchas
- Yahoo double-array: `team[0]` = properties, `team[1]` = sub-resources, `team[2]` = standings.
- Game key changes each season — resolved via `/games;game_codes=mlb;seasons=YYYY`.
- Ohtani appears twice (batter + pitcher); strip `\s*\((batter|pitcher)\)` for name joins and match on name + player type.
- Roster PUT XML: use `<position>` (not `<selected_position>`), `<roster>` as root.
- 2FA detection: `'challenge-selector' in url` (NOT `'challenge' in url`).

## Collectables (`bball/collectables`)

- `ebay.py`: `Ebay` read-only client (Browse API via client-credentials token): `search`, `auctions_ending`, `item`, `items`, `refinements`, `sold`, `comps`, `find_deals`. Credentials: `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET` (env or `.env`).
- `cards.py`: title parsing (grader, grade, rookie, auto, serial, lot) and valuation (`score_listings` → median comp price per grade bucket, `good_listings`).
- eBay retired the Finding API (`findCompletedItems`) in 2025. Sold prices come only from Marketplace Insights (limited release, needs eBay approval, 90 days of history); without it `comps` falls back to active fixed-price asking prices.
- Card singles category 261328; condition ids 2750 (graded) / 4000 (ungraded). Default Browse quota is 5,000 calls/day.

## Web (`web/`)

- Modules live in `web/src/modules/{research,fantasy,collectables}/`, each with a `routes.tsx` (routes + sidebar nav) and an `api.ts` (types + TanStack Query hooks).
- Add a page: default-export component, then `{ path, lazy: page(() => import("./pages/X")) }` in the module's `routes.tsx`.
- Shared: `@/components/data` (DataTable, StatCard, Empty/Error/LoadingState), `@/components/data/columns` (`columnsFromMeta` for `{columns, rows}` API tables), `@/lib/api` (`api.get/post`, `ApiError`).
- Stat glossary: `@/lib/glossary` (`describeStat(key)`); `StatLabel` shows it as a header tooltip. DataTable / ServerDataTable string headers get it automatically; custom `<table>`s wrap headers in `<StatLabel statKey=… />`. Standings tables use `standings.<key>` (plain `GB` = ground balls). Add entries when new stat columns appear.
- Raw data browser: `/research/data/:source/:dataset` → `GET /api/data/datasets/{source}/{dataset}` (server-side filter/sort/paging, filter syntax in `api/tabular.py`), rendered with `ServerDataTable`.
- Fantasy dev mocks: append `?mock=1` in `npm run dev` to serve Yahoo endpoints from `modules/fantasy/dev/mocks.ts` (excluded from production builds).
