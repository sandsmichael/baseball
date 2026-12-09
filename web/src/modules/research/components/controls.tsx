import { useState, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuLabel, DropdownMenuPortal,
  DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuSeparator,
  DropdownMenuSub, DropdownMenuSubContent, DropdownMenuSubTrigger, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn } from "@/lib/utils"
import { useSeasons } from "../api"
import { seasonList } from "../lib"

/** Labelled control wrapper used in filter bars. */
export function Field({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div role="group" aria-label={label} className={cn("flex min-w-0 flex-col gap-1", className)}>
      <span className="text-xs font-medium text-muted-foreground" aria-hidden>
        {label}
      </span>
      {children}
    </div>
  )
}

/** Row of filter controls above a table. */
export function FilterBar({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mb-4 flex flex-wrap items-end gap-3", className)}>{children}</div>
}

export function SeasonSelect({
  value,
  onChange,
  min,
  className,
}: {
  value: number | undefined
  onChange: (season: number) => void
  /** Earliest selectable season (default: first season in the data). */
  min?: number
  className?: string
}) {
  const { data } = useSeasons()
  const seasons = data ? seasonList(Math.max(min ?? data.first, data.first), data.last) : value ? [value] : []
  const recent = seasons.slice(0, 5)
  const older = seasons.slice(5)
  const decades = [...new Set(older.map((year) => Math.floor(year / 10) * 10))]
  const yearItems = (years: number[]) => (
    <DropdownMenuRadioGroup value={value ? String(value) : ""} onValueChange={(year) => onChange(Number(year))}>
      {years.map((year) => (
        <DropdownMenuRadioItem key={year} value={String(year)} className="tabular py-1.5">
          {year}
        </DropdownMenuRadioItem>
      ))}
    </DropdownMenuRadioGroup>
  )
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className={cn("w-28 justify-between tabular", className)} aria-label="Season">
          {value ?? "Season"}
          <ChevronDown className="size-4 text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="max-h-96 w-44" align="start">
        <DropdownMenuLabel>Recent seasons</DropdownMenuLabel>
        {yearItems(recent)}
        {decades.length > 0 && <>
          <DropdownMenuSeparator />
          <DropdownMenuLabel>Earlier seasons</DropdownMenuLabel>
        </>}
        {decades.map((decade) => (
          <DropdownMenuSub key={decade}>
            <DropdownMenuSubTrigger className="tabular py-1.5">{decade}s</DropdownMenuSubTrigger>
            <DropdownMenuPortal>
              <DropdownMenuSubContent className="max-h-(--radix-dropdown-menu-content-available-height) w-28 overflow-y-auto">
                {yearItems(older.filter((year) => year >= decade && year < decade + 10))}
              </DropdownMenuSubContent>
            </DropdownMenuPortal>
          </DropdownMenuSub>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** Segmented control built on Tabs (no panels). */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  className,
}: {
  value: T
  onChange: (v: T) => void
  options: { value: T; label: ReactNode }[]
  className?: string
}) {
  return (
    <Tabs value={value} onValueChange={(v) => onChange(v as T)} className={className}>
      <TabsList className="max-w-full justify-start overflow-x-auto">
        {options.map((o) => (
          <TabsTrigger key={o.value} value={o.value} className="px-2.5">
            {o.label}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  )
}

/**
 * Numeric input that commits on Enter/blur (avoids refetching on every keystroke).
 * Empty input commits `null` (= API default).
 */
export function CommitNumberInput({
  value,
  onCommit,
  placeholder,
  className,
  ariaLabel,
}: {
  value: number | null
  onCommit: (v: number | null) => void
  placeholder?: string
  className?: string
  ariaLabel?: string
}) {
  const [draft, setDraft] = useState(value === null ? "" : String(value))
  const [synced, setSynced] = useState(value)
  if (synced !== value) {
    setSynced(value)
    setDraft(value === null ? "" : String(value))
  }
  const commit = () => {
    const n = draft.trim() === "" ? null : Number(draft)
    if (n !== null && (!Number.isFinite(n) || n < 0)) return setDraft(value === null ? "" : String(value))
    if (n !== value) onCommit(n)
  }
  return (
    <Input
      type="number"
      inputMode="numeric"
      min={0}
      value={draft}
      placeholder={placeholder}
      aria-label={ariaLabel}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
      className={cn("h-8 w-24 tabular", className)}
    />
  )
}
