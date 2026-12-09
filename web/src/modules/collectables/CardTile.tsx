import { money } from "./priceFormatting"
import type { ReactNode } from "react"
import { Check, X, TriangleAlert, ExternalLink, Gem } from "lucide-react"
import { Button } from "@/components/ui/button"
import { listingChecks, reviewedListing } from "./listingChecks"
import type { ReviewedListing } from "./ProspectCards"
import type { Listing } from "./api"
import type { ListingFilters } from "./queryScatterData"
const SERIAL_BADGE_HUES: Record<number, number> = { 499: 215, 299: 185, 250: 275, 99: 145, 75: 225, 50: 45, 25: 25, 10: 315, 5: 0, 1: 60 }

export function CardTile({ row: raw, playerName, filters, children, gradeLabel, priceComparison }: { row: Listing & Partial<ReviewedListing>; playerName: string; filters: ListingFilters; children?: ReactNode; gradeLabel?: string; priceComparison?: ReactNode }) {
  const row = reviewedListing(raw)
  const checks = listingChecks(row, playerName, filters)
  const serial = row.serial ?? (row.is_499 ? 499 : null)
  const badgeHue = serial == null ? 0 : SERIAL_BADGE_HUES[serial] ?? (serial * 137.508) % 360
  const badgeSaturation = serial === 499 ? 15 : 75
  const currency = row.currency || "USD"
  const auction = row.format === "auction"
  const remaining = Date.parse(row.end_time ?? "") - filters.now
  const minutesLeft = Math.max(0, Math.ceil(remaining / 60_000))
  const timeColor = remaining <= 3_600_000 ? "text-red-700 dark:text-red-400" : remaining <= 86_400_000 ? "text-amber-700 dark:text-amber-400" : "text-green-700 dark:text-green-400"
  const total = row.price != null && row.shipping != null ? row.price + row.shipping : null
  return <article className="flex flex-col overflow-hidden rounded-xl border bg-background shadow-sm">
    <div className="relative flex h-56 items-center justify-center bg-muted/25 p-4">
      {row.image_url ? <img src={row.image_url} alt={row.title} loading="lazy" className="h-full w-full object-contain" /> : <Gem className="size-12 text-muted-foreground" />}
      {serial != null && <span className="absolute left-3 top-3 rounded-full border px-2.5 py-1 text-xs font-semibold shadow-sm" style={{ backgroundColor: `hsl(${badgeHue} ${badgeSaturation}% 92%)`, color: `hsl(${badgeHue} ${badgeSaturation}% 22%)`, borderColor: `hsl(${badgeHue} ${badgeSaturation}% 72%)` }}>/{serial} { /\b(refractors?|xfractor|superfractor)\b/i.test(row.title) ? "refractor" : "numbered" }</span>}
    </div>
    <div className="flex flex-1 flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs"><span className="rounded-full bg-muted px-2 py-1 font-medium">{auction ? "Auction" : "Buy It Now"}</span><span className="text-muted-foreground">{gradeLabel ?? (row.price_grade === "psa10" ? "PSA 10" : row.price_grade === "psa9" ? "PSA 9" : row.price_grade === "raw" ? "Raw" : "Other / uncertain grade")}</span></div>
      <h3 className="line-clamp-3 text-sm font-medium leading-relaxed" title={row.title}>{row.title}</h3>
      <div className="rounded-lg bg-muted/30 p-3"><div className={priceComparison ? "grid grid-cols-[minmax(0,1fr)_auto] items-start gap-3" : undefined}><div className="min-w-0 @container"><p className="text-xs text-muted-foreground">{auction ? "Current bid" : "Asking price"}</p><p className="mt-1 text-3xl font-semibold tracking-tight tabular-nums" style={priceComparison ? { fontSize: "clamp(1rem, 22cqw, 1.875rem)" } : undefined}>{row.price == null ? "Price unavailable" : money(row.price, currency)}</p><p className="mt-1 text-xs text-muted-foreground">{row.shipping == null ? "Shipping not specified" : row.shipping === 0 ? "Free shipping" : `+ ${money(row.shipping, currency)} shipping`}</p></div>{priceComparison}</div>{total != null && <p className="mt-2 border-t pt-2 text-xs">{money(total, currency)} total before tax</p>}</div>
      {auction && <p className="text-xs text-muted-foreground">{row.bids ?? 0} bids{row.end_time ? ` · Ends ${new Date(row.end_time).toLocaleString()}` : ""}{Number.isFinite(remaining) && <span className={`ml-2 font-semibold tabular-nums ${timeColor}`}>{remaining <= 0 ? "Ended" : `${Math.floor(minutesLeft / 60)}h ${minutesLeft % 60}m remaining`}</span>}</p>}
      {row.seller && <p className="text-xs text-muted-foreground">Seller: {row.seller}{row.seller_feedback_pct != null ? ` · ${row.seller_feedback_pct}% positive` : ""}</p>}
      <ul aria-label="Listing requirements" className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        {checks.map(check => <li key={check.label} title={check.detail} className={`flex items-start gap-1.5 ${check.warning ? "text-yellow-700 dark:text-yellow-400" : check.passed ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}`}>
          {check.warning ? <TriangleAlert aria-hidden="true" className="mt-0.5 size-3 shrink-0" /> : check.passed ? <Check aria-hidden="true" className="mt-0.5 size-3 shrink-0" /> : <X aria-hidden="true" className="mt-0.5 size-3 shrink-0" />}
          <span><span className="sr-only">{check.warning ? "Warning: " : check.passed ? "Pass: " : "Fail: "}</span>{check.label}</span>
        </li>)}
      </ul>
      {children}
      {row.review.sources.length > 0 && <div className="text-xs text-muted-foreground">Year evidence: {row.review.sources.filter(url => /^https:\/\//.test(url)).map((url, index) => <a key={url} href={url} target="_blank" rel="noreferrer" className="mr-2 text-primary underline">Source {index + 1}</a>)}</div>}
      {row.url && /^https:\/\//.test(row.url) && <Button asChild className="mt-auto w-full"><a href={row.url} target="_blank" rel="noreferrer">View on eBay<ExternalLink className="size-4" /></a></Button>}
    </div>
  </article>
}

