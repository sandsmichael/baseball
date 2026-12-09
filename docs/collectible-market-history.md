# Collectible market history

The numbered autograph discounts query covers 1st Bowman and Topps RC autos
numbered /250, /299 and /499 across the top 200 batting and top 75 pitching WAR
players. Query results include only PSA 10 and PSA 9. The table groups /250, /299 and /499 auction counts beneath each PSA grade; other grades remain archived but are not shown.

## Identity and valuation

Values are grouped by player, card family, set, year, issue, parallel, print-run
denominator and PSA grade. Purple and purple wave are distinct, even at the same
print run. /250, /299 and /499 never share prices. Missing parallel names on the
new /250 and /299 listings remain unverified and unvalued. Card tiles reuse the
shared numbered badge, display the parallel, and support a print-run filter.

The permanent SQLite ledger is at
`data/collectables/bowman_discounts/market.sqlite3`. Query eligibility requires
`source_provider=ebay_marketplace_insights`, `observation_kind=confirmed_sale`,
and the database dataset. The eBay completed-sale adapter writes this provenance;
live item lookups do not. Individual records must also pass date, USD price and
matching card identity checks. Merely naming eBay as an aggregator's marketplace
does not make that record eligible.

Default samples use all eligible sales in the last 90 days. All dates/30/90 days
and All sales/Last 5/10/15 are independent: apply the date window before the
newest-sale count limit. Median, P25 and P75 use the same sample; quartiles use
linear interpolation. Values are recalculated when the board is read.

## Collection

- `baseball-market-discover.timer`: 00:00 and 12:00 UTC, all universe players,
  independent of the UI's ending window. Searches include all three print runs.
- `baseball-market-watch.service`: continuously targets tracked listings at
  60/30/10 seconds before end, then 15 seconds, 2 minutes and 1 hour afterward.
- `baseball-market-sales.timer`: daily at 01:00 UTC, imports direct eBay
  completed-sale records. Provider failures remain visible in Collection.
- `baseball-market-backfill.timer`: daily at 03:00 UTC, replays saved eligible
  eBay sale observations without making new provider calls.

Discovery and import jobs share a lock; the time-sensitive watcher runs
independently. Discovery checkpoints progress. Failed items do not discard
successful results. Auctions beginning and ending between discovery runs can be
missed. Network delays and outages can prevent final-minute observations.
A final observed bid or an estimated sold quantity never proves a sale.

## Source policy and current limits

The user disabled Courtyard and other external valuation sources in favor of the
application's eBay workflow. Scheduled jobs no longer invoke Courtyard or PSA.
Their links, estimates and linking controls are removed from this query. The
1,152 previously imported Courtyard records remain archived for audit purposes,
but are excluded from eligible-sale counts, identity references, fair values,
discounts and backfill. Old imports cannot re-enter through saved scans.

At this change, eligible eBay sales total zero: Browse works for live auctions,
but Marketplace Insights sold-history access is unavailable for this account.
Values therefore remain blank until confirmed matching eBay sales are obtained.
Scheduling bid observations alone does not populate the sale ledger.

## Operations

```sh
systemctl list-timers 'baseball-market-*'
systemctl status baseball-market-watch
journalctl -u baseball-market-discover -u baseball-market-watch
curl http://127.0.0.1:8020/api/collectables/bowman-discounts/collection-status
```

Units are tracked under `deploy/systemd/`. Existing secret configuration is
reused. Do not restart the API during a manual scan. Collection runs separately.
