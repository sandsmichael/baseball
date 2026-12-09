export type PriceGrade = "raw" | "psa9" | "psa10"
export type GradePrice = { median: number | null; count: number; auction_count: number; unverified_year_count: number }
export type Pricing = { serials?: Record<string, GradePrice>; raw?: GradePrice; psa9?: GradePrice; psa10?: GradePrice; count: number; matched_count: number; excluded_grade_count: number; as_of: string; basis: string; possibly_truncated: boolean }
export const priceGrades = [{ value: "raw", label: "Raw" }, { value: "psa9", label: "PSA 9" }, { value: "psa10", label: "PSA 10" }] as const

export type PriceBucket = { value: string; label: string }
export function priceBuckets(serials: boolean, prices: (Pricing | null | undefined)[] = []): PriceBucket[] {
  if (!serials) return [...priceGrades]
  const numbers = new Set(["299", "99", "75", "50", ...prices.flatMap(price => Object.keys(price?.serials ?? {}))])
  return [...numbers].sort((a, b) => Number(b) - Number(a)).map(value => ({ value, label: `/${value}` }))
}
export function bucketPrice(pricing: Pricing | null | undefined, bucket: string): GradePrice | undefined {
  return bucket === "raw" || bucket === "psa9" || bucket === "psa10" ? pricing?.[bucket] : pricing?.serials?.[bucket]
}
