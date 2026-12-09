import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

interface PageHeaderProps {
  title: ReactNode
  description?: ReactNode
  /** Right-aligned controls (buttons, selects). */
  actions?: ReactNode
  /** Small line above the title, e.g. a breadcrumb or category. */
  eyebrow?: ReactNode
  /** Rendered below the header row (e.g. RouteTabs). */
  children?: ReactNode
  className?: string
}

export function PageHeader({ title, description, actions, eyebrow, children, className }: PageHeaderProps) {
  return (
    <div className={cn("mb-6 flex flex-col gap-4", className)}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-1">
          {eyebrow && <div className="text-xs font-medium text-muted-foreground">{eyebrow}</div>}
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description && <p className="text-sm text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  )
}
