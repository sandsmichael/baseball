import type { LucideIcon } from "lucide-react"
import type { ReactNode } from "react"
import { Card } from "@/components/ui/card"
import { cn, fmtSigned } from "@/lib/utils"

interface StatCardProps {
  label: ReactNode
  value: ReactNode
  /** Secondary line under the value. */
  hint?: ReactNode
  icon?: LucideIcon
  /** Numeric change; positive renders green unless `invertDelta` (e.g. ERA). */
  delta?: number | null
  deltaDigits?: number
  deltaSuffix?: string
  invertDelta?: boolean
  className?: string
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  delta,
  deltaDigits = 0,
  deltaSuffix = "",
  invertDelta = false,
  className,
}: StatCardProps) {
  const good = delta != null && (invertDelta ? delta < 0 : delta > 0)
  const bad = delta != null && (invertDelta ? delta > 0 : delta < 0)
  return (
    <Card className={cn("gap-1 px-4 py-4", className)}>
      <div className="flex items-center justify-between gap-2 text-xs font-medium text-muted-foreground">
        <span className="truncate">{label}</span>
        {Icon && <Icon className="size-4 shrink-0" />}
      </div>
      <div className="flex items-baseline gap-2">
        <span className="tabular text-2xl font-semibold tracking-tight">{value}</span>
        {delta != null && (
          <span
            className={cn(
              "tabular text-xs font-medium",
              good && "text-emerald-600 dark:text-emerald-400",
              bad && "text-red-600 dark:text-red-400",
              !good && !bad && "text-muted-foreground",
            )}
          >
            {fmtSigned(delta, deltaDigits)}
            {deltaSuffix}
          </span>
        )}
      </div>
      {hint && <div className="truncate text-xs text-muted-foreground">{hint}</div>}
    </Card>
  )
}
