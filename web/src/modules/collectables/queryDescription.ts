import type { ProspectQuery } from "./ProspectQueries"
import type { GradeSource } from "../research/gradeSource"

type DescriptionOptions = {
  queryId: ProspectQuery; hours: number; grade: string
  excludePitchers: boolean; playerSearch: string; activeOnly: boolean; gradeSource: GradeSource
}

export function queryDescription({ queryId, hours, excludePitchers, gradeSource }: DescriptionOptions) {
  const cosmic = queryId === "cosmic-war100", auctions = queryId === "fv45"
  return [
    { label: "Players", text: `${cosmic ? "Top 100 qualified batters and top 25 qualified pitchers by season WAR; two-way players appear once." : auctions ? "Active FanGraphs prospects with FV 40+, including players outside ranked top lists; graduates excluded." : "FanGraphs overall top 250 plus each organization’s top 25; graduates excluded."} ${excludePitchers ? "Hitters-only filter is enabled." : "Hitters and pitchers are included."} ${!cosmic ? `Displayed ${gradeSource === "pipeline" ? "MLB Pipeline" : "FanGraphs"} grades do not change FanGraphs eligibility.` : ""}` },
    { label: "Cards", text: cosmic ? "Player, Cosmic Chrome, rookie/RC, refractor and one numbered print run must appear in the title. Autographs are optional; rookie status is title-based. Lots, rookie-cup and explicit non-rookie/non-refractor titles are excluded." : `Titles must identify the player, 1st/first Bowman and auto/autograph. Non-auto, in-person autographs and known year mismatches are excluded. ${auctions ? "Numbered refractors /499, /299, /250 or /99 are required." : "Only /499 listings are displayed, although searches can retrieve other refractors."} Unknown years stay visible with a failed year check.` },
    { label: "Listings", text: `${auctions ? `Auctions only, ${hours ? `ending within ${hours} hours` : "with no ending-time limit"}; expired or missing end times are excluded.` : "Auctions and Buy It Now listings."} US-located baseball cards; up to 10,000 listings per player. ${cosmic ? "All grades are combined within each print run." : "The grade selector filters displayed listings."}` },
    { label: "Active results only", text: cosmic ? "Keep players with a scanned listing passing the player, card, serial, positive USD price and active-listing checks. No independent year verification is required." : "Keep players with at least one scanned listing passing all card, grade, year, price and activity checks. Missing year evidence does not pass. Saved medians alone do not qualify a player." },
    { label: "Prices", text: `${auctions ? "Columns show median current bids by print run from the current filtered listings; no median history is saved." : cosmic ? "Saved medians group asking prices/current bids by print run, combining grades." : "Saved /499 medians separate Raw, PSA 9 and PSA 10; other/conflicting grades are excluded."} These are active prices, not completed-sale fair values. Shipping and tax are excluded. Displayed dollars are rounded; calculations retain precision. ${!auctions ? "History is separate by query; display filters do not rewrite saved medians." : ""}` },
    { label: "Search and cache", text: "Search listings refreshes prices for the current player selection. Progress counts completed player requests, including failures; retries reset the count. Results are cached in this browser. A failed search retains prior results; timestamps and source links remain available in expanded rows." },
  ]
}
