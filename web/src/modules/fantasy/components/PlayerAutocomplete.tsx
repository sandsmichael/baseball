import { Loader2 } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { cn } from "@/lib/utils"
import { useAutocomplete, type PlayerRow } from "../api"
import { StatusBadge } from "./common"

function useDebounced<T>(value: T, ms = 250) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

/** Yahoo player autocomplete: type, arrow through suggestions, Enter to pick (or search the raw text). */
export function PlayerAutocomplete({ initial = "", onSelect, className }: {
  initial?: string
  onSelect: (name: string) => void
  className?: string
}) {
  const [text, setText] = useState(initial)
  const [open, setOpen] = useState(false)
  const q = useDebounced(text.trim())
  const ac = useAutocomplete(q)
  const players = ac.data?.players ?? []
  const wrap = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onDown = (e: MouseEvent) => wrap.current && !wrap.current.contains(e.target as Node) && setOpen(false)
    document.addEventListener("mousedown", onDown)
    return () => document.removeEventListener("mousedown", onDown)
  }, [])

  const pick = (name: string) => {
    setText(name)
    setOpen(false)
    onSelect(name)
  }

  const show = open && q.length >= 2

  return (
    <div ref={wrap} className={cn("relative", className)}>
      <Command
        shouldFilter={false}
        className="overflow-visible rounded-lg! border bg-background p-0"
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false)
          // Enter with nothing highlighted → search the typed text.
          if (e.key === "Enter" && (!show || players.length === 0) && text.trim().length >= 2) pick(text.trim())
        }}
      >
        <CommandInput
          value={text}
          onValueChange={(v) => {
            setText(v)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          placeholder="Search a player — e.g. Skenes, Tucker, Ohtani…"
          className="h-9"
        />
        {show && (
          <div className="absolute inset-x-0 top-full z-30 mt-1 rounded-lg bg-popover shadow-lg ring-1 ring-foreground/10">
            <CommandList className="max-h-80 p-1">
              {ac.isFetching && players.length === 0 ? (
                <div className="flex items-center gap-2 px-3 py-3 text-sm text-muted-foreground">
                  <Loader2 className="size-4 animate-spin" /> Searching…
                </div>
              ) : (
                <CommandEmpty>No players match “{q}”.</CommandEmpty>
              )}
              {players.map((p: PlayerRow) => (
                <CommandItem key={p.player_key} value={p.player_key} onSelect={() => pick(p.name)} className="gap-3 py-2">
                  {p.headshot_url ? (
                    <img src={p.headshot_url} alt="" className="size-7 shrink-0 rounded-full bg-muted object-cover" />
                  ) : (
                    <div className="size-7 shrink-0 rounded-full bg-muted" />
                  )}
                  <span className="font-medium">{p.name}</span>
                  <span className="truncate text-xs text-muted-foreground">
                    {p.team} · {p.positions}
                  </span>
                  <span className="ml-auto">
                    <StatusBadge status={p.status} />
                  </span>
                </CommandItem>
              ))}
            </CommandList>
          </div>
        )}
      </Command>
    </div>
  )
}
