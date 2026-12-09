import { useState } from "react"
import { toast } from "sonner"
import { PageHeader } from "@/components/layout/PageHeader"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Segmented } from "../research/components/controls"
import { Query } from "../research/components/Query"
import { useParam } from "../research/lib"
import ProspectWatchlist from "./ProspectWatchlist"
import CardTargets from "./CardTargets"
import { useWatchlists, useCreateWatchlist, type WatchlistKind } from "./watchlistsApi"

export default function Watchlists() {
  const query = useWatchlists()
  const create = useCreateWatchlist()
  const [selected, setSelected] = useParam("list", "prospects")
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState("")
  const [kind, setKind] = useState<WatchlistKind>("prospects")
  return <>
    <PageHeader title="My watchlist" />
    <Query query={query} errorTitle="Couldn’t load watchlists">{({ rows }) => {
      const current = rows.find((list) => list.id === selected) ?? rows[0]
      if (!current) return null
      return <>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-0 max-w-full" aria-label="Watchlists">
            <Segmented value={current.id} onChange={setSelected} options={rows.map((list) => ({ value: list.id, label: list.name }))} />
          </div>
          <Button variant="outline" onClick={() => setCreating(!creating)} aria-expanded={creating}>New watchlist</Button>
        </div>
        {creating && <form className="mb-6 flex flex-wrap items-end gap-3 rounded-lg border p-4" onSubmit={(event) => {
          event.preventDefault()
          create.mutate({ name: name.trim(), kind }, {
            onSuccess: (list) => { setSelected(list.id); setName(""); setCreating(false); toast.success(`${list.name} created`) },
            onError: (error) => toast.error(error.message),
          })
        }}>
          <label className="flex flex-col gap-1 text-sm">List name<Input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. 2027 targets" /></label>
          <label className="flex min-w-0 max-w-full flex-col gap-1 text-sm">List type
            <select aria-label="List type" className="h-9 max-w-full rounded-md border bg-background px-3" value={kind} onChange={(event) => setKind(event.target.value as WatchlistKind)}>
              <option value="prospects">Prospects</option><option value="cards">Players whose cards I’m tracking</option>
            </select>
          </label>
          <Button disabled={!name.trim() || create.isPending}>{create.isPending ? "Creating…" : "Create watchlist"}</Button>
          <Button type="button" variant="ghost" disabled={create.isPending} onClick={() => setCreating(false)}>Cancel</Button>
        </form>}
        {current.id === "cards" ? <>
          <CardTargets />
          <details className="mt-4 border-t pt-3"><summary className="cursor-pointer text-sm font-medium">Watched players</summary><div className="pt-3"><ProspectWatchlist key={current.id} listId={current.id} /></div></details>
        </> : <ProspectWatchlist key={current.id} listId={current.id} />}
      </>
    }}</Query>
  </>
}
