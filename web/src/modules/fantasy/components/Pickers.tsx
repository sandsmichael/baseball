import type { ReactNode } from "react"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import { useDraftSystems } from "../api"

interface Option {
  value: string
  label: ReactNode
  disabled?: boolean
}

/** Compact labelled select. */
export function Picker({
  value,
  onChange,
  options,
  label,
  className,
  placeholder,
}: {
  value: string
  onChange: (v: string) => void
  options: Option[]
  label?: string
  className?: string
  placeholder?: string
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger size="sm" className={cn("min-w-28", className)} aria-label={label}>
        {label && <span className="text-muted-foreground">{label}</span>}
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        <SelectGroup>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value} disabled={o.disabled}>
              {o.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}

/** FanGraphs projection system select. `includePreseason` adds preseason-only systems (flagged). */
export function SystemPicker({
  value,
  onChange,
  includePreseason = false,
  extra,
  label = "Proj",
  className,
}: {
  value: string
  onChange: (v: string) => void
  includePreseason?: boolean
  /** Extra leading options, e.g. `{ value: "season", label: "Season stats" }`. */
  extra?: Option[]
  label?: string
  className?: string
}) {
  const systems = useDraftSystems().data?.systems ?? [{ key: value, label: value, preseason_only: false }]
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger size="sm" className={cn("min-w-32", className)} aria-label="Projection system">
        <span className="text-muted-foreground">{label}</span>
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        {extra && (
          <SelectGroup>
            {extra.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectGroup>
        )}
        <SelectGroup>
          {extra && <SelectLabel>Projections</SelectLabel>}
          {systems
            .filter((s) => includePreseason || !s.preseason_only)
            .map((s) => (
              <SelectItem key={s.key} value={s.key}>
                {s.label}
                {s.preseason_only && <span className="text-xs text-muted-foreground">preseason</span>}
              </SelectItem>
            ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}
