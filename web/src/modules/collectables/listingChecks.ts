import type { Listing } from "./api"
import type { ReviewedListing } from "./ProspectCards"
import { auctionSerials, mlbAuctionSerials, type ListingFilters } from "./queryScatterData"

export type ListingCheck = { label: string; passed: boolean; warning?: boolean; detail?: string }
function bowmanYearCheck(review: ReviewedListing["review"]): ListingCheck {
  const unknown = review.expected_year == null || review.listing_year == null
  return {
    label: unknown ? "1st Bowman year unverified" : "1st Bowman year",
    passed: !unknown && review.year_verified && review.listing_year === review.expected_year,
    warning: unknown,
    detail: review.expected_year == null
      ? "No sourced year reference for this player. This is missing evidence, not a year mismatch; the title's 1st Bowman check is separate."
      : review.listing_year == null ? `Expected ${review.expected_year}; listing year unavailable`
      : `Expected ${review.expected_year}; listing ${review.listing_year}`,
  }
}
export function rookieYearCheck(review: ReviewedListing["review"]): ListingCheck {
  const matched = review.year_verified && review.expected_year != null && review.listing_year === review.expected_year
  const logo = review.rc_logo_verified === true
  const plusOne = review.expected_year != null && review.listing_year === review.expected_year + 1
  return { label: plusOne && !logo ? "Rookie year +1" : "Rookie year / RC logo", passed: matched || logo,
    warning: plusOne && !matched && !logo,
    detail: logo ? "RC logo confirmed on this listing image" : matched ? "Matches sourced rookie-card year" : plusOne ? "One year after sourced rookie year; RC logo needs confirmation" : "Rookie year does not match or is unknown; RC logo needs confirmation" }
}
const normalize = (text: string) => text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()

export function hasAutograph(title: string): boolean {
  const text = normalize(title)
  return /\b(autos?|autographs?|autographed)\b/.test(text) && !/\b(no|non|not|without)(?: an?)? (autos?|autographs?|autographed)\b|\bnonauto\b|\bin person\b/.test(text)
}

/** Old session results remain visible, but missing evidence never becomes a pass. */
export function reviewedListing(row: Listing & Partial<ReviewedListing>): ReviewedListing {
  return { ...row, is_499: row.is_499 ?? false, price_grade: row.price_grade ?? null,
    review: row.review ?? { evidence: [], sources: [], method: "Not reviewed; rescan", year_verified: false, expected_year: null, listing_year: null } }
}

/** Shared by card badges and the Active Listings Only player filter. */
export function listingChecks(row: ReviewedListing, playerName: string, filters: ListingFilters): ListingCheck[] {
  const title = normalize(row.title ?? "")
  const words = new Set(title.split(" "))
  const nameWords = normalize(playerName).split(" ").filter(Boolean)
  const end = Date.parse(row.end_time ?? "")
  const active = row.format === "auction" ? Number.isFinite(end) && end > filters.now : row.end_time ? Number.isFinite(end) && end > filters.now : true
  const checks: ListingCheck[] = [
    { label: "Player match", passed: nameWords.length > 0 && nameWords.every(word => words.has(word)) },
  ]
  if (filters.profile === "card-watchlist") {
    checks.splice(0, checks.length, ...(row.review.checks ?? [{ label: "Saved query match", passed: false, detail: "Rescan to check the saved query and condition." }]))
  } else if (filters.profile === "bowman-discounts") {
    checks.push(...(row.review.checks ?? [{ label: "Historical sale review", passed: false, detail: "Historical sale evidence is unavailable; refresh this player." }]))
  } else if (filters.profile === "topps" || filters.profile === "bowman-war") {
    checks.push(
      ...(filters.profile === "bowman-war" ? [
        { label: "1st Bowman", passed: words.has("bowman") && (words.has("1st") || words.has("first")) },
        { label: "Autograph", passed: /\b(autos?|autographs?|autographed)\b/.test(title) && !/\b(no|non|not|without)(?: an?)? (autos?|autographs?|autographed)\b|\bnonauto\b|\bin person\b/.test(title) },
      ] : [
        { label: "Topps", passed: words.has("topps") },
        { label: "Autograph", passed: hasAutograph(row.title) },
        { label: "Rookie / RC", passed: /\b(rc|rookie)\b/.test(title) && !/\b(non|not|no)\s*(rc|rookie)\b|\brookie cup\b/.test(title) },
      ]),
      { label: "Supported numbered refractor", passed: mlbAuctionSerials.some(serial => serial === row.serial) && /\b(refractors?|xfractor|superfractor)\b/.test(title) && !/\b(non|not|no)\s*(refractors?|xfractor|superfractor)\b/.test(title), detail: row.serial ? `/${row.serial}` : "One unambiguous print-run denominator required" },
      filters.profile === "bowman-war"
        ? bowmanYearCheck(row.review)
        : rookieYearCheck(row.review),
      { label: "Selected grade", passed: filters.grade === "all" || row.price_grade === filters.grade },
    )
  } else if (filters.profile === "player-watchlist") {
    checks.push({ label: "Selected grade", passed: filters.grade === "all" || row.price_grade === filters.grade })
  } else if (filters.cosmic) {
    checks.push(
      { label: "Cosmic Chrome", passed: words.has("cosmic") && words.has("chrome") },
      { label: "Rookie / RC", passed: /\b(rc|rookie)\b/.test(title) && !/\b(non|not|no)\s*(rc|rookie)\b|\brookie cup\b/.test(title), detail: "Based on listing title; rookie year is not independently verified." },
      { label: "Refractor", passed: /\brefractors?\b/.test(title) && !/\b(non|not|no)\s*refractor\b/.test(title) },
      { label: filters.grade === "all" ? "Numbered serial" : `Serial /${filters.grade}`, passed: !!row.serial && (filters.grade === "all" || String(row.serial) === filters.grade), detail: row.serial ? `/${row.serial}` : "No unambiguous serial found" },
    )
  } else {
    checks.push(
      { label: "1st Bowman", passed: words.has("bowman") && (words.has("1st") || words.has("first")) },
      { label: "Autograph", passed: /\b(autos?|autographs?|autographed)\b/.test(title) && !/\b(no|non|not|without)(?: an?)? (autos?|autographs?|autographed)\b|\bnonauto\b|\bin person\b/.test(title) },
      ...(filters.auctions ? [
        { label: "Refractor /499, /299, /250, /99", passed: auctionSerials.some(serial => serial === row.serial) && /\b(refractors?|xfractor|superfractor)\b/.test(title) && !/\b(non|not|no)\s*refractor\b/.test(title), detail: row.serial ? `/${row.serial}` : "Serial number required" },
      ] : [{ label: "Refractor /499", passed: row.is_499 }]),
      { label: filters.grade === "all" ? filters.auctions ? "Any grade" : "Raw / PSA 9 / PSA 10" : filters.grade === "raw" ? "Raw grade" : filters.grade === "psa9" ? "PSA 9 grade" : "PSA 10 grade", passed: filters.auctions && filters.grade === "all" || row.price_grade != null && (filters.grade === "all" || row.price_grade === filters.grade) },
      { label: "Year match", passed: row.review.year_verified && row.review.expected_year != null && row.review.listing_year === row.review.expected_year,
        detail: row.review.expected_year == null ? "Expected year unavailable" : `Expected ${row.review.expected_year}; listing ${row.review.listing_year ?? "unknown"}` },
    )
  }
  checks.push(
    { label: "USD price", passed: row.currency === "USD" && row.price != null && Number.isFinite(row.price) && row.price > 0 },
    { label: "Active listing", passed: active, detail: "Based on the last scan and available end time." },
  )
  if (filters.auctions) checks.push(
    { label: "Auction", passed: row.format === "auction" },
    { label: filters.hours === 0 ? "Ending: no limit" : `Ends within ${filters.hours}h`, passed: active && Number.isFinite(end) && (filters.hours === 0 || end - filters.now < filters.hours * 3600_000) },
  )
  return checks
}

export const passesListingChecks = (row: ReviewedListing, playerName: string, filters: ListingFilters) =>
  listingChecks(row, playerName, filters).every(check => check.passed || (filters.profile === "bowman-war" && check.warning === true))
