import type { ReactNode } from "react"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { describeStat } from "@/lib/glossary"
import { cn } from "@/lib/utils"

interface StatLabelProps {
  /** Column key to look up in the glossary (e.g. "wRC+", "pfxFA%"). */
  statKey: string
  /** Displayed text; also tried in the glossary when the key is unknown. Defaults to ``statKey``. */
  label?: ReactNode
  className?: string
  fallbackDescription?: string
}

/**
 * A stat abbreviation that shows its full name and description on hover.
 * Renders plain text when the glossary doesn't know the stat.
 */
export function StatLabel({ statKey, label, className, fallbackDescription }: StatLabelProps) {
  const info = describeStat(statKey) ?? (typeof label === "string" ? describeStat(label) : undefined)
    ?? (fallbackDescription ? { name: statKey, description: fallbackDescription } : undefined)
  const text = label ?? statKey
  if (!info) return <span className={className}>{text}</span>
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          className={cn(
            "cursor-help underline decoration-muted-foreground/40 decoration-dotted underline-offset-[3px]",
            className,
          )}
        >
          {text}
        </span>
      </TooltipTrigger>
      <TooltipContent side="top" className="flex-col items-start gap-0.5 text-left font-normal">
        <span className="font-semibold">{info.name}</span>
        {info.description && <span className="text-background/80">{info.description}</span>}
      </TooltipContent>
    </Tooltip>
  )
}
