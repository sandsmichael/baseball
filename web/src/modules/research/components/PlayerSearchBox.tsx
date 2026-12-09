import { Loader2, Search } from "lucide-react"
import { useId, useState } from "react"
import { useNavigate } from "react-router"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"
import { usePlayerSearch, type PlayerSearchResult } from "../api"
import { searchResultHref, useDebounced } from "../lib"

/** Typeahead player search. Enter on no selection goes to the full search page. */
export function PlayerSearchBox({
  className,
  autoFocus,
  placeholder = "Search players — e.g. Babe Ruth, Ohtani…",
  onSelect,
  excludedIds = [],
  disabled = false,
}: {
  className?: string
  autoFocus?: boolean
  placeholder?: string
  onSelect?: (player: PlayerSearchResult) => void
  excludedIds?: number[]
  disabled?: boolean
}) {
  const navigate = useNavigate()
  const listId = useId()
  const [q, setQ] = useState("")
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const debounced = useDebounced(q.trim(), 200)
  const { data, isFetching, isError, isPlaceholderData } = usePlayerSearch(disabled ? "" : debounced, 8)
  const results = debounced.length >= 2 && debounced === q.trim() && !isPlaceholderData
    ? (data?.players ?? []).filter((p) => (p.id ?? p.mlbam_id) && !excludedIds.includes((p.id ?? p.mlbam_id)!)) : []
  const show = open && debounced.length >= 2

  const go = (p: PlayerSearchResult) => {
    setOpen(false)
    if (onSelect) {
      onSelect(p)
      setQ("")
      setActive(-1)
    } else navigate(searchResultHref(p))
  }

  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        value={q}
        autoFocus={autoFocus}
        disabled={disabled}
        aria-label={onSelect ? "Add player to comparison" : "Search players"}
        placeholder={placeholder}
        role="combobox"
        aria-expanded={show}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={show && active >= 0 && results[active] ? `${listId}-${active}` : undefined}
        onChange={(e) => {
          setQ(e.target.value)
          setOpen(true)
          setActive(-1)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault()
            setActive((a) => Math.min(a + 1, results.length - 1))
          } else if (e.key === "ArrowUp") {
            e.preventDefault()
            setActive((a) => Math.max(a - 1, -1))
          } else if (e.key === "Enter") {
            e.preventDefault()
            if (active >= 0 && results[active]) go(results[active])
            else if (onSelect && results[0]) go(results[0])
            else if (!onSelect && q.trim().length >= 2) navigate(`/research/players?q=${encodeURIComponent(q.trim())}`)
          } else if (e.key === "Escape") setOpen(false)
        }}
        className="h-10 pr-9 pl-9"
      />
      {isFetching && (
        <Loader2 className="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />
      )}
      {show && (
        <ul
          id={listId}
          role="listbox"
          className="absolute inset-x-0 top-full z-50 mt-1 max-h-80 overflow-y-auto rounded-lg border bg-popover p-1 text-popover-foreground shadow-md"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted-foreground">{isError ? "Search failed. Try again." : isFetching || debounced !== q.trim() ? "Searching…" : "No matching players available."}</li>
          ) : (
            results.map((p, i) => (
              <li id={`${listId}-${i}`} key={`${p.id}-${p.mlbam_id}`} role="option" aria-selected={i === active}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => go(p)}
                  onMouseEnter={() => setActive(i)}
                  className={cn(
                    "flex w-full items-center justify-between gap-3 rounded-md px-2.5 py-1.5 text-left text-sm",
                    i === active && "bg-accent text-accent-foreground",
                  )}
                >
                  <span className="truncate font-medium">{p.name}</span>
                  <span className="shrink-0 text-xs text-muted-foreground tabular">{p.years ?? ""}</span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  )
}
