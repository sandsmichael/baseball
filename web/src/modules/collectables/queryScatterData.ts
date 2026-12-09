import type { Player, ReviewedListing } from "./ProspectCards"
import type { Pricing } from "./prospectPricing"

export const mlbAuctionSerials = [499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1] as const
export const auctionSerials = [499, 299, 250, 99] as const

export type ListingFilters = { profile?: "bowman-war" | "topps" | "player-watchlist" | "card-watchlist" | "bowman-discounts"; cosmic: boolean; auctions: boolean; grade: string; hours: number; now: number }
export function filterQueryListings(rows: ReviewedListing[], filters: ListingFilters) {
  const { cosmic, auctions, grade, hours, now } = filters
  return rows.filter(row => (cosmic || auctions || row.is_499) &&
    (grade === "all" || (cosmic ? String(row.serial) : row.price_grade) === grade) &&
    (!auctions || (row.serial != null && ((filters.profile === "topps" || filters.profile === "bowman-war") ? mlbAuctionSerials.some(serial => serial === row.serial) : auctionSerials.some(serial => serial === row.serial)) && /\b(refractors?|xfractor|superfractor)\b/i.test(row.title) && !/\b(non|not|no)[ -]*refractor\b/i.test(row.title) && row.format === "auction" && Date.parse(row.end_time ?? "") > now &&
      (hours === 0 || Date.parse(row.end_time ?? "") < now + hours * 3600_000))))
}

/** An empty successful scan is still the latest snapshot; never fall back by bucket. */
export function latestPricing(...snapshots: (Pricing | null | undefined)[]): Pricing | undefined {
  return snapshots.reduce<Pricing | undefined>((latest, snapshot) => {
    if (!snapshot) return latest
    return !latest || Date.parse(snapshot.as_of) > Date.parse(latest.as_of) ? snapshot : latest
  }, undefined)
}

export type ScatterResult = { player: Player; pricing?: Pricing }
export type PricePoint = Player & { bucket: string; y: number; count: number; fetchedAt: string; truncated: boolean }
/** Plot the same persisted snapshots as the table, including newly saved scan responses. */
export function queryPricePoints(results: ScatterResult[], cosmic: boolean, grade = "all"): PricePoint[] {
  return results.flatMap(({ player, pricing }) => {
    if (!pricing) return []
    const buckets = cosmic ? Object.entries(pricing.serials ?? {}) :
      (["raw", "psa9", "psa10"] as const).map(bucket => [bucket, pricing[bucket]] as const)
    return buckets.flatMap(([bucket, price]) => {
      if (grade !== "all" && bucket !== grade || !price || price.count <= 0 ||
        price.median == null || !Number.isFinite(price.median) || price.median <= 0) return []
      return [{ ...player, bucket, y: price.median, count: price.count,
        fetchedAt: pricing.as_of, truncated: pricing.possibly_truncated }]
    })
  })
}

/** Session-only current-bid medians; these never enter the saved price history. */
export function auctionSerialMedians(rows: ReviewedListing[], filters: ListingFilters, serials: readonly number[] = auctionSerials) {
  const prices = new Map<number, number[]>()
  const seen = new Set<string>()
  for (const row of filterQueryListings(rows, { ...filters, cosmic: false, auctions: true })) {
    if (seen.has(row.item_id) || row.currency !== "USD" || row.price == null || !Number.isFinite(row.price) || row.price <= 0) continue
    seen.add(row.item_id)
    const values = prices.get(row.serial!) ?? []
    values.push(row.price)
    prices.set(row.serial!, values)
  }
  return Object.fromEntries(serials.map(serial => {
    const values = (prices.get(serial) ?? []).sort((a, b) => a - b)
    const mid = Math.floor(values.length / 2)
    const median = !values.length ? null : values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2
    return [serial, { median: median == null ? null : Math.round(median * 100) / 100, count: values.length }]
  }))
}
