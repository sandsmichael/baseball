import type { UseQueryResult } from "@tanstack/react-query"
import { Loader2, RotateCw, type LucideIcon } from "lucide-react"
import { useEffect, useState, type ReactNode } from "react"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { isYahooUnavailable } from "../api"
import { fmtAge, SCORING_LABEL, slotTone, statusTone, TONE_CLASS, baseSlot, type Tone } from "../lib"
import { YahooSetup } from "./YahooGate"

// ── Badges ────────────────────────────────────────────────────────────────────

export function ToneBadge({ tone, children, className, mono }: { tone: Tone; children: ReactNode; className?: string; mono?: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center rounded-md px-1.5 text-[11px] leading-none font-medium whitespace-nowrap",
        mono && "font-mono tracking-tight",
        TONE_CLASS[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function SlotBadge({ slot, className }: { slot: string; className?: string }) {
  const s = baseSlot(slot)
  return (
    <ToneBadge tone={slotTone(s)} mono className={cn("min-w-9 justify-center", className)}>
      {s}
    </ToneBadge>
  )
}

export function StatusBadge({ status }: { status?: string | null }) {
  if (!status) return null
  return <ToneBadge tone={statusTone(status)}>{status.toUpperCase()}</ToneBadge>
}

const SCORING_TONE: Record<string, Tone> = { categories: "info", points: "warn", roto: "accent" }
export function ScoringBadge({ method }: { method: string }) {
  return <ToneBadge tone={SCORING_TONE[method] ?? "neutral"}>{SCORING_LABEL[method] ?? method}</ToneBadge>
}

// ── Cache age + refresh ───────────────────────────────────────────────────────

function useNow(intervalMs = 15_000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(t)
  }, [intervalMs])
  return now
}

interface Refreshable {
  data?: { cached_age?: number | null } | undefined
  dataUpdatedAt: number
  isFetching: boolean
  refresh: () => Promise<unknown>
}

/** "Updated 3m ago ⟳" — server cache age plus time since fetch; the button bypasses the server cache. */
export function CacheStatus({ query, className }: { query: Refreshable; className?: string }) {
  const now = useNow()
  const cached = query.data?.cached_age
  const age = query.dataUpdatedAt ? (cached ?? 0) + (now - query.dataUpdatedAt) / 1000 : null
  return (
    <div className={cn("flex items-center gap-1 text-xs text-muted-foreground", className)}>
      {age !== null && (
        <span className={cn("tabular", age > 600 && "text-amber-700 dark:text-amber-400")}>{fmtAge(age)} ago</span>
      )}
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label="Refresh from Yahoo"
            disabled={query.isFetching}
            onClick={() => void query.refresh()}
          >
            <RotateCw className={cn(query.isFetching && "animate-spin")} />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Refresh from Yahoo</TooltipContent>
      </Tooltip>
    </div>
  )
}

// ── Layout ────────────────────────────────────────────────────────────────────

interface SectionCardProps {
  title: ReactNode
  icon?: LucideIcon
  count?: number
  description?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
}

/** Card with a compact header row: icon, title, count, description, right-side actions. */
export function SectionCard({ title, icon: Icon, count, description, actions, children, className, bodyClassName }: SectionCardProps) {
  return (
    <Card className={cn("min-w-0 gap-0 py-0", className)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          {Icon && <Icon className="size-4 shrink-0 text-muted-foreground" />}
          <h2 className="truncate text-sm font-semibold">{title}</h2>
          {count !== undefined && (
            <span className="tabular rounded-full bg-muted px-1.5 text-xs font-medium text-muted-foreground">{count}</span>
          )}
        </div>
        {description && <p className="hidden text-xs text-muted-foreground lg:block">{description}</p>}
        {actions && <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className={cn("p-4", bodyClassName)}>{children}</div>
    </Card>
  )
}

/** Small segmented control. */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  className,
  "aria-label": ariaLabel,
}: {
  value: T
  onChange: (v: T) => void
  options: { value: T; label: ReactNode; icon?: LucideIcon }[]
  className?: string
  "aria-label"?: string
}) {
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      spacing={0}
      value={value}
      aria-label={ariaLabel}
      onValueChange={(v) => v && onChange(v as T)}
      className={className}
    >
      {options.map(({ value: v, label, icon: Icon }) => (
        <ToggleGroupItem key={v} value={v} className="data-[state=on]:bg-primary data-[state=on]:text-primary-foreground">
          {Icon && <Icon />}
          {label}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  )
}

// ── Query rendering ───────────────────────────────────────────────────────────

interface QueryViewProps<T> {
  query: Pick<UseQueryResult<T>, "data" | "error" | "isPending" | "isError" | "refetch">
  children: (data: T) => ReactNode
  loading?: ReactNode
  /** Treat this data as empty and render `empty` instead. */
  isEmpty?: (data: T) => boolean
  empty?: ReactNode
  errorTitle?: string
}

/** Loading → error (503 shows the Yahoo setup card) → empty → content. */
export function QueryView<T>({ query, children, loading, isEmpty, empty, errorTitle }: QueryViewProps<T>) {
  if (query.isError) {
    if (isYahooUnavailable(query.error)) return <YahooSetup compact error={query.error} />
    return <ErrorState error={query.error} title={errorTitle} onRetry={() => void query.refetch()} />
  }
  if (query.isPending || query.data === undefined) return <>{loading ?? <LoadingState variant="table" count={5} />}</>
  if (isEmpty?.(query.data)) return <>{empty}</>
  return <>{children(query.data)}</>
}

/** Muted inline "all clear" line. */
export function InlineNote({ icon: Icon, children, className }: { icon?: LucideIcon; children: ReactNode; className?: string }) {
  return (
    <p className={cn("flex items-center gap-1.5 py-1 text-xs text-muted-foreground", className)}>
      {Icon && <Icon className="size-3.5 shrink-0" />}
      {children}
    </p>
  )
}

// ── Confirm dialog ────────────────────────────────────────────────────────────

interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: ReactNode
  description?: ReactNode
  children?: ReactNode
  confirmLabel?: string
  destructive?: boolean
  pending?: boolean
  onConfirm: () => void
}

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirmLabel = "Confirm",
  destructive,
  pending,
  onConfirm,
}: ConfirmDialogProps) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          {description && <AlertDialogDescription>{description}</AlertDialogDescription>}
        </AlertDialogHeader>
        {children}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction variant={destructive ? "destructive" : "default"} disabled={pending} onClick={onConfirm}>
            {pending && <Loader2 className="animate-spin" />}
            {confirmLabel}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
