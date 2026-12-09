import { PageHeader } from "@/components/layout/PageHeader"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useParam } from "../research/lib"
import BowmanDiscounts from "./BowmanDiscounts"
import PlayerCardQueries from "./PlayerCardQueries"
import CardTargets from "./CardTargets"
import { ProspectCards } from "./ProspectCards"

export type ProspectQuery = "top-prospects" | "fv45" | "cosmic-war100"
const prospectQueries = [
  { value: "bowman-discounts", label: "Auctions - Discounts Auto" },
  { value: "bowman-war-auctions", label: "Auctions - MLB 1st Bowman Refractor Auto" },
  { value: "topps-war-auctions", label: "Auctions - MLB Rookie RC Refractor Auto" },
  { value: "fv45", label: "Auctions - Prospect 1st Bowman Refractor Auto" },
  { value: "top-prospects", label: "Listings - Prospect 1st Bowman Refractor Auto" },
  { value: "card-watchlist", label: "Card Watchlist — Matching Offerings" },
  { value: "player-watchlist", label: "Player Watchlist" },
  { value: "cosmic-war100", label: "Cosmic Chrome Rookie RC Ref WAR B100+P25" },
] as const

export default function ProspectQueries() {
  const [queryParam, setQuery] = useParam("query", "top-prospects")
  const query: ProspectQuery | "bowman-discounts" | "bowman-war-auctions" | "topps-war-auctions" | "player-watchlist" | "card-watchlist" = queryParam === "bowman-discounts" ? "bowman-discounts" : queryParam === "bowman-war-auctions" || queryParam === "topps-war-auctions" || queryParam === "player-watchlist" ? queryParam : queryParam === "card-watchlist" ? "card-watchlist" : queryParam === "cosmic-war100" ? "cosmic-war100" : queryParam === "fv45" ? "fv45" : "top-prospects"
  const defaultHours = query === "bowman-discounts" ? 12 : 24
  const [hoursParam, setHours] = useParam("hours", String(defaultHours))
  const hours = [0, 6, 12, 24, 48, 120].includes(Number(hoursParam)) ? Number(hoursParam) : defaultHours
  const queryControls = <>
      <div className="grid min-w-0 flex-[2_1_16rem] gap-1">
        <label htmlFor="prospect-query" className="block text-xs font-medium text-muted-foreground">Query</label>
        <Select value={query} onValueChange={setQuery}>
          <SelectTrigger title={prospectQueries.find(option => option.value === query)?.label} id="prospect-query" className="h-9 data-[size=default]:h-9 w-full min-w-0"><SelectValue /></SelectTrigger>
          <SelectContent>{prospectQueries.map(option => <SelectItem key={option.value} value={option.value}>{option.label}</SelectItem>)}</SelectContent>
        </Select>
      </div>
      {(query === "bowman-discounts" || query === "fv45" || query === "topps-war-auctions" || query === "bowman-war-auctions") && <div className="grid w-28 shrink-0 gap-1">
        <label htmlFor="auction-window" className="block text-xs font-medium text-muted-foreground">Ending within</label>
        <Select value={String(hours)} onValueChange={setHours}>
          <SelectTrigger id="auction-window" className="h-9 data-[size=default]:h-9 w-full"><SelectValue /></SelectTrigger>
          <SelectContent>{[0, 6, 12, 24, 48, 120].map(value => <SelectItem key={value} value={String(value)}>{value === 0 ? "No limit" : value >= 48 ? `${value / 24} days` : `${value} hours`}</SelectItem>)}</SelectContent>
        </Select>
      </div>}
    </>
  return <>
    <PageHeader title="Query results"  />
    {query === "bowman-discounts" ? <BowmanDiscounts key={`bowman-${hours}`} hours={hours} queryControls={queryControls} /> : query === "bowman-war-auctions" || query === "topps-war-auctions" || query === "player-watchlist" ? <PlayerCardQueries key={`${query}-${hours}`} bowman={query === "bowman-war-auctions"} auctions={query !== "player-watchlist"} hours={hours} queryControls={queryControls} /> : query === "card-watchlist" ? <CardTargets view="offerings" queryControls={queryControls} /> :
      <ProspectCards key={`${query}-${query === "fv45" ? hours : 24}`} queryControls={queryControls} queryId={query} hours={query === "fv45" ? hours : 24} />}
  </>
}
