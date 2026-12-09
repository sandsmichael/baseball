import { Loader2 } from "lucide-react"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

interface LoadingStateProps {
  /** "spinner" (default), "table" (skeleton rows) or "cards" (skeleton stat cards). */
  variant?: "spinner" | "table" | "cards"
  label?: string
  /** Rows for "table", cards for "cards". */
  count?: number
  className?: string
}

export function LoadingState({ variant = "spinner", label = "Loading…", count, className }: LoadingStateProps) {
  if (variant === "table") {
    return (
      <div className={cn("space-y-2", className)} aria-busy aria-label={label}>
        <Skeleton className="h-8 w-full" />
        {Array.from({ length: count ?? 8 }, (_, i) => (
          <Skeleton key={i} className="h-7 w-full opacity-70" />
        ))}
      </div>
    )
  }
  if (variant === "cards") {
    return (
      <div className={cn("grid gap-4 sm:grid-cols-2 lg:grid-cols-4", className)} aria-busy aria-label={label}>
        {Array.from({ length: count ?? 4 }, (_, i) => (
          <Skeleton key={i} className="h-24 rounded-xl" />
        ))}
      </div>
    )
  }
  return (
    <div className={cn("flex items-center justify-center gap-2 py-14 text-sm text-muted-foreground", className)}>
      <Loader2 className="size-4 animate-spin" />
      {label}
    </div>
  )
}
