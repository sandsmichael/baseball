# Product preferences

- Prospect research reports show original FanGraphs prose in player rows with excerpts and an ellipsis/read-full-report dialog, not a stats table or generated research brief.

- Prospect lists exclude FanGraphs graduates by player ID. MLB promotion alone does not end prospect eligibility; refresh older caches when eligibility metadata is added.

- Collectables Queue entry keeps entry simple: search query, optional personal fair value, and PSA grade/ungraded condition (also supported in query text). Store automatic estimates separately with source and timestamp. Keep deal thresholds automatic; do not add max price, discount, or notes inputs.

- PSA grade choices are whole numbers 1–10 only; do not offer half grades.

- Prospect scans: only confirm that “1st” refers to Bowman (1st Bowman / Bowman 1st), then compare the listing year with the player’s sourced expected 1st Bowman year. Keep the original auto/refractor search. Do not add factory-card-number, set-family, autograph authentication, condition, item-specifics, lot, redemption or aftermarket-signature gates. Missing metadata must not empty the results; display unverified years.

- Keep prospect watchlist actions on individual prospect profiles, not in leaderboard or watchlist tables.

- Keep prospect reports in compact, standard-height table rows with single-line, width-truncated excerpts and a full-report dialog on click. Use one Prospects sidebar link and top-of-page pills for view switching.

- Exclude the phrase “in person” from prospect card listings (including in-person punctuation). Keep players collapsed by default. Show /499 listing medians, sample counts and dates in rankings, labeled as active asking prices/current bids rather than completed sales.

- FanGraphs Top 100 card searches belong in their own prospect page tab, separate from the user-maintained watchlist; never nest them inside a watchlist filter.

- Show player positions beside their names in FanGraphs Top 100 player rows.

- Retain timestamped per-player /499 1st Bowman median observations for time-series charts; preserve prior snapshots, sample counts and pricing basis instead of overwriting history.

- Require auto/autograph wording in both the eBay search and accepted listing titles for 1st Bowman refractor scans. Exclude non-auto titles from results and /499 medians; do not mix older unfiltered observations into the corrected price series.

- Projection leaderboards use z-scores exclusively for fantasy value methodology. Do not expose a percentile value-method option there or let an old valuation URL parameter restore it.

- Provide a prospect scatter view of median /499 1st Bowman autograph card price versus FanGraphs rank or FV, with a pitcher-exclusion filter and original + FV grades preserved.

- Give the Collectables prospect price scatter its own sidebar tab. Label dots with player last names where they fit, avoiding overlapping labels and preserving a clean chart.

- Track /499 1st Bowman autograph refractor medians separately for raw and PSA 10 card grades. Exclude other/uncertain grading from both, keep separate counts/history, and never treat autograph grade 10 as card grade PSA 10.

- Match 1st/first, Bowman, and auto/autograph variants as separate case-insensitive whole words anywhere in the title, in any order; no adjacency or phrase-order rule. Continue checking the player and year.

- Collectables My watchlist is a standalone sidebar destination, separate from FanGraphs Top Prospects. The FanGraphs card list and price scatter cover ranks 1–200.

- Collectables FanGraphs coverage is the deduplicated union of overall ranks 1–200 and each organization’s ranks 1–10, including players without an overall rank. Show organization ranks and never invent an overall rank for unranked prospects.

- Prospect Auction 45+ is a separate Collectables sidebar scan across all active FV 45+ prospects (not just ranked lists), using the existing unordered first/Bowman/autograph and year checks. Show only auctions with strictly 0–6 hours remaining, across all parallels and grades; keep the auction subset out of median-price history.

- FanGraphs Top Prospects includes a player-name search box and an Exclude pitchers toggle. Listing scans and retry actions operate on the filtered player list, with matching counts and clear empty states.

- Prospect Auction 45+ defaults to a 24-hour ending window with dropdown options 2, 6, 12, 24 hours and 2 days. Apply the same selection to eBay queries, server validation, and displayed results.

- Collectables query-result player headers must show present/future scouting tool grades alongside overall FV and median prices while collapsed; expanded details or report popups alone do not satisfy header visibility.

- Keep Collectables player-card headers on one consolidated row, including FV, median prices, and present/future tool grades. Use compact labels and horizontal overflow on narrow screens instead of wrapping grades onto another line.

- In Collectables player headers, place present/future tool grades between the player name and blue overall FV. Only PSA median prices belong to the right of FV; keep raw medians in expanded details and status information before FV.

- Collectables scatter belongs in a Show scatter popup on Query results, using successful results from the selected query and shared player/listing filters. Do not load an independent top-prospects dataset or expose a separate Price scatter sidebar page.

- Every prospect grade view needs a FanGraphs / MLB Pipeline source selector, including tables, card headers, profiles, reports and the query scatter popup. Remember the selection across pages. MLB projected grades must not be presented as current grades or silently filled with FanGraphs values when unavailable.

- Card search targets and deal scanning belong inside the default Cards watchlist. Preserve the former queue’s browser-saved searches, fair values, estimates and paused states; remove its standalone navigation and redirect old queue links to Cards.

- Keep the Cards watchlist dense like the prospect table: searchable compact rows, inline actions and scanning controls, add/edit in a dialog, listing results in a table, and explanatory copy collapsed. Avoid tall cards, persistent large forms and repeated headings.

- Player pages use role-specific graphics and keep season-by-season tables. Pitcher pages must hide batting across history, Statcast and projections, including historical pitchers with batting records; do not classify roles by career WAR. Remove summary tiles and show arm angle, arsenal velocity/usage, Stuff+ and matched MLB movement comparisons.

- Pitcher diagrams also show measured release extension and longitudinal distance from home plate in feet. Use Statcast release_pos_y when present; label 60.5 minus extension as an estimate only when needed. Keep measurements tied to the selected season/pitch.

- Collectables query universes: auctions use FV 40+; Bowman uses overall top 250 plus each organization’s top 25. Cards query results group by saved card search, with all sellers’ matching listings inside the expanded row. Preserve saved searches and fair values.

- Player Watchlist card queries search all card types for saved players, grouped by player across sellers. Keep Topps rookie refractor auctions separate from Cosmic and Bowman, using the top 100 batting + top 25 pitching WAR universe.

- Reuse the Bowman auction CardTile and listingChecks for new collectible scans. Topps RC checks require player, rookie designation, sourced card year, numbered refractor, grade, price and auction timing. Missing rookie-year evidence stays unverified; MLB debut is not a card-year reference. Watchlists reuse presentation with saved-query-specific checks rather than imposing Bowman requirements.

- Pitch-movement graphics must visibly state viewpoint, arm/glove sides and gravity-relative vertical break. Positive break is not upward flight; comparison connectors are not trajectories. Label the actual FanGraphs same-hand/type weighted benchmark rather than implying Savant’s comparable-pitch average.

- Statcast chart presets should update X, Y and bubble value in one URL update, retain manual controls, distinguish batting/pitching metrics, and disable unavailable season combinations without dropping table rows.

- Topps RC auction table price columns group by refractor print-run denominator, using the shared auction median calculation. PSA grade is a filter, not the table’s price grouping. Include additional observed serials rather than restricting Topps to Bowman’s four print runs.

- Bowman /499 Discounts fair values must use historical completed sales only. Never substitute active asking prices, active bids, or unsourced price-guide estimates; leave grades without sale evidence unvalued.

- All collectible queries, including Bowman /499 Discounts, must reuse the standard expandable player table and shared CardTile/listingChecks green-red checklist. Put query-specific sale estimates, discounts, bid ceilings and historical evidence inside CardTile's existing children slot; do not replace listing cards with a second bespoke table.

- Bowman /499 Discounts defaults to auctions ending within 12 hours; preserve an explicitly selected ending window.

- Bowman Discounts covers top 200 batting WAR and top 75 pitching WAR. Show PSA 10 and PSA 9 separately in the player table, with grade-specific historical values. Matching results only hides player rows with no cards after the active time/grade/discount filters, while scanning still covers the full searched player universe.

- The /499 Discounts query includes Topps MLB rookie/RC autograph cards alongside 1st Bowman, using standard text checks and sourced rookie-card years. Preserve unknown-year listings with red checks, exclude known year mismatches, and keep historical values separate by card type, Topps set, parallel, year, issue and PSA grade.

- Show a running completed/total player count beside query scan controls, updating after each attempted player and retaining completion/stopped status with any retry count.

- Show historical P25, median, and P75 prominently beside the current listing price, with distinct labeled colors. Use the same matching completed-sale sample for all three; retain median-based discounts.

- Topps rookie checks pass on a matching sourced rookie year OR confirmed RC logo on the listing image. Keep year +1 visible with a yellow warning when the logo is unconfirmed; other unverified years remain red. RC title text alone is not image evidence.
- Known shipping is never a listing requirement. Compare bid plus shipping when available, otherwise bid alone; label unknown-shipping exclusions and keep delivered total unknown.

- Discover collectible auctions every 12 hours and independently target known auctions at 60/30/10 seconds before closing. Persist actual bid observations, but never call a final observed bid a confirmed sale. Daily imports, backfill, durable deduplicated sale events and configurable 30/90-day plus last-5/10/15 samples replace the fixed five-sale cap.
- Keep optional PSA transaction estimates distinct from the database estimate. The user asked to ignore PSA spec 11437783 when inaccessible and has no provider account: disable its requests and hide empty PSA controls; retain existing acceptable history and report sold-source limitations honestly.
- Courtyard sales discovery must follow the entire current WAR universe dynamically, including new members, rather than a hand-selected player list. Keep dated transactions separate by exact card identity and PSA grade; expose missing coverage and provider access failures without substituting asking prices or guide estimates.
- Superseding the Courtyard request: the numbered auto query includes /250, /299 and /499 with separate card/set/year/issue/parallel/denominator/PSA-grade comps. Show the actual variation in existing card tiles and offer a compact print-run filter. Use only direct confirmed sales from our eBay workflow; remove Courtyard and PSA imports/links/valuations from this query. Preserve old records only as an excluded audit archive. Final bids are not confirmed sales.

- The numbered auto query now displays only PSA 10 and PSA 9, with no grade selector. Use two-level shared table headers: PSA grade above /250, /299 and /499 counts, preserving compact rows and per-variation sorting.

- Order numbered autograph variation columns and print-run choices /499, /299, /250 within each PSA grade.

- Display query-result currency values as whole dollars (nearest dollar, no decimal places), consistently across tables and expanded price displays. Preserve raw precision for calculations and sorting.
- Added a separate 1st Bowman Auto Ref WAR B100-P25 auction query by reusing the Topps RC WAR auction page and its qualified player universe exactly. Preserve its controls, numbered refractor columns, cache isolation and auction window; replace only the card identity and year review with 1st Bowman autograph checks.
- Use the shared outlined/filled toggle-button pattern with aria-pressed for Active results only on the Bowman and Topps WAR auction pages; do not use a checkbox.
- Query dropdown names/order: Auctions - Discounts; Auctions - MLB 1st Bowman Refractor; Auctions - MLB Rookie RC Refractor; Auctions - Prospect 1st Bowman Refractor; Listings - Prospect 1st Bowman Refractor; Card Watchlist — Matching Offerings; Player Watchlist. Retain the unmentioned Cosmic query last.

- MLB Bowman WAR year references currently use a different ID namespace from prospect reference data. Missing year evidence must show a yellow unverified warning, not a red mismatch, and must not hide otherwise-matching live auctions under Active results only. Do not invent verified years or reuse name-only matches; genuine known year conflicts still fail.

- All eight collectible query pages use shared collapsed-by-default Methodology bullet lists, one compact controls row, Search listings and Active results only labels, and a visible current-run completed/total progress indicator. Count completed requests including failures, reset on each run/retry, preserve cached results, and retain Stop state. Keep explanatory copy in Methodology; operational errors and empty states remain visible.

- All four auction query families must explicitly search and require auto/autograph wording. Topps MLB RC auctions now require autographs too. Append Auto to the five applicable Auctions/Listings dropdown names; Cosmic and general watchlists retain their broader scope. Cached non-auto Topps listings must be filtered out immediately.

- Every player name in collectible query result tables and plotted-result tables links to its internal Abner MLB/prospect profile in a new tab. Keep row expansion independent by stopping link-click propagation; retain season for prospect/watchlist profiles. Card-search rows without a player identity remain card-search rows, not guessed player links.
