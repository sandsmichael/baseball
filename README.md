# Abner

Baseball research, fantasy league management, and draft prep, backed by a local historical data store.

Part of Michael Sands's personal project portfolio at `https://sandsmichael.com/`.
The public research address is `https://sandsmichael.com/abner/research` (live over HTTPS as of 2026-11-22). Its nginx configuration and deployment guide live in `/home/ubuntu/code/accession/portfolio/`. Public hosting serves a snapshot of `web/dist-public` and exposes research reads only; personal fantasy accounts, saved watchlists, collectables, and write operations remain private. Local services and SSH access retain their existing behavior. Build with `npm run build -- --base=/abner/ --outDir=dist-public`, then deploy the public bundle using the portfolio deployment script.

- **Research**: player profiles, batting/pitching/team leaderboards back to 1871, Statcast (2015+), standings, data store status.
- **Fantasy**: every Yahoo league in one place (rosters, lineups, matchups, waivers, transactions, roster alerts, auto-start SPs) plus draft prep (rankings, projections, ADP value, targets).
- **Collectables**: live eBay baseball card listings, player searches, price/grade filters, and watchlists.

## Layout

```
bball/   Python library: data retrieval + .pkl store, research analytics, fantasy/Yahoo logic
api/     FastAPI backend (thin routers over bball)
web/     React frontend (Vite, React 19, TypeScript, Tailwind v4, shadcn/ui, TanStack)
data/    local .pkl data store (gitignored)
docs/    ARCHITECTURE.md, API.md
deploy/  systemd unit files
tests/   pytest suite
```

## Data

`bball.BaseballData` is the single entry point for stats. It reads through the `.pkl` store and fetches on a miss.

```python
from bball import BaseballData

bd = BaseballData()
bd.batting('2015-2025')          # FanGraphs player-seasons, ~475 columns, 1871+
bd.pitching(1968)
bd.team_batting(2024)
bd.statcast_batting(2024)        # merged Savant leaderboards (EV, expected, sprint, bat tracking)
bd.projections('bat', 'steamer')
bd.pitches('2024-07-01', '2024-07-07')   # pitch-level Statcast
bd.player('Shohei Ohtani')
```

The same store can be filled from the command line:

```bash
python -m bball status
python -m bball fetch batting --seasons 2020-2024
python -m bball backfill --start 1871 --datasets batting,pitching,team_batting,team_pitching
```

Sources: the FanGraphs JSON API, Baseball Savant, Baseball-Reference, MLB StatsAPI and the Chadwick register.

## Running

```bash
pip install -e .[dev]
uvicorn api.main:app --port 8020                     # API
cd web && npm install && npm run dev                 # frontend dev server on :5173 (proxies /api → :8020)
pytest                                               # tests (add -m network for live-source checks)
```

On the EC2 box, the `baseball-api` (:8020) and `baseball-web` (:5180) systemd services keep the site running (`deploy/systemd/`).

### Yahoo

Create an OAuth app at developer.yahoo.com. Put `yahoo_oauth.json` in `secrets/` and Yahoo login details in `.env`, then restart `baseball-api`.

### eBay account deletion callback

The dedicated `baseball-ebay-notifications` systemd service listens on localhost:8021.
Nginx exposes only `https://accessioniq.com/api/ebay/account-deletion` from that service,
including while Accession's maintenance page is active. The route has no navigation link
or API documentation and sends `noindex` / `no-store` headers; it is publicly reachable.

In eBay Developer Portal → Application Keys → Notifications → Marketplace Account Deletion,
enter that exact endpoint (no trailing slash), your alert email, and the value of
`EBAY_VERIFICATION_TOKEN` from the gitignored `.env`. Save and send a test notification.
The token is separate from the eBay client secret. `EBAY_NOTIFICATION_ENDPOINT` must exactly
match the URL saved in the portal. The callback uses the production keyset to retrieve eBay's
notification verification keys; eBay access failures return 503 so delivery can be retried.

GET handles the SHA-256 ownership challenge. POST verifies eBay's ECDSA signature before
saving notifications idempotently to `data/ebay-notifications/inbox.sqlite3` (private permissions).
Only a successful database commit is acknowledged with 202. No payloads or signatures are logged.
Check service health with `systemctl status baseball-ebay-notifications` and service events
with `journalctl -u baseball-ebay-notifications`.

**Deletion processing is still pending implementation.** This is a durable notification inbox,
not an automated deletion worker. Received notifications have `status='pending'`; an operator
must process them and remove affected stored data. In particular, Collectables watchlists
currently save listing/seller data in each browser's localStorage, which this server cannot
remotely erase. Do not treat a successful portal challenge or test notification as proof that
end-to-end deletion is complete. Implement browser storage cleanup and processing before
relying on persistent live watchlists. Do not expose the inbox through a public route.
