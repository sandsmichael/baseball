import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, errorText } from "@/lib/api"

interface DraftSave {
  id: string; name: string; context: string; order: string[]
  created_at: string; updated_at: string; revision: number
}
type Action = "create" | "rename" | "delete" | "load"

export function DraftSaveControls({ context, order, dirty, onLoad, onSaved, onDelete, onBusy }: {
  context: string; order: string[]; dirty: boolean
  onLoad: (order: string[]) => void; onSaved: (order: string[]) => void; onDelete: () => void; onBusy: (busy: boolean) => void
}) {
  const client = useQueryClient()
  const queryKey = ["draft-saves", context]
  const query = useQuery({ queryKey, queryFn: () => api.get<{ saves: DraftSave[] }>("/fantasy/draft/saves", { context }) })
  const [active, setActive] = useState<DraftSave | null>(null)
  const [action, setAction] = useState<Action | null>(null)
  const [target, setTarget] = useState<DraftSave | null>(null)
  const [name, setName] = useState("")
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const saves = query.data?.saves ?? []
  const load = (save: DraftSave) => {
    setActive(save); onLoad(save.order); setMessage(`Loaded “${save.name}”`); setError(""); setAction(null)
  }
  const requestLoad = (save: DraftSave) => {
    if (dirty) { setTarget(save); setAction("load") } else load(save)
  }
  const mutation = useMutation({
    onMutate: () => onBusy(true),
    onSettled: () => onBusy(false),
    mutationFn: async ({ mode, snapshot }: { mode: "create" | "update" | "rename" | "delete"; snapshot: string[] }) => {
      if (mode === "create") return api.post<DraftSave>("/fantasy/draft/saves", { name: name.trim(), context, order: snapshot })
      if (!active) throw new Error("Choose a saved version first.")
      if (mode === "delete") {
        await api.delete(`/fantasy/draft/saves/${active.id}`, { params: { revision: active.revision } })
        return null
      }
      return api.put<DraftSave>(`/fantasy/draft/saves/${active.id}`, {
        name: mode === "rename" ? name.trim() : active.name,
        revision: active.revision, ...(mode === "update" ? { order: snapshot } : {}),
      })
    },
    onSuccess: async (save, { mode, snapshot }) => {
      setActive(save); setAction(null); setError("")
      if (mode === "delete") { onDelete(); setMessage("Saved version deleted. The current working order is still available.") }
      else if (mode === "rename") setMessage(`Renamed to “${save!.name}”`)
      else { onSaved(snapshot); setMessage(`Saved “${save!.name}”`) }
      await client.invalidateQueries({ queryKey })
    },
    onError: (err) => { setError(errorText(err)); void query.refetch() },
  })
  const open = (mode: Action) => { setError(""); setName(mode === "rename" ? active?.name ?? "" : ""); setAction(mode) }
  const busy = mutation.isPending
  const run = (mode: "create" | "update" | "rename" | "delete") => {
    setError(""); mutation.mutate({ mode, snapshot: [...order] })
  }
  return <div className="space-y-2">
    <div className="flex flex-wrap items-center gap-2">
      <Select value={active?.id ?? ""} disabled={busy || query.isPending} onValueChange={(id) => {
        const save = saves.find((s) => s.id === id); if (save) requestLoad(save)
      }}>
        <SelectTrigger className="w-56" aria-label="Saved draft versions"><SelectValue placeholder={query.isPending ? "Loading saves…" : "Load a saved version"} /></SelectTrigger>
        <SelectContent>{saves.map((save) => <SelectItem key={save.id} value={save.id}>{save.name}</SelectItem>)}</SelectContent>
      </Select>
      <Button size="sm" disabled={busy || !order.length} onClick={() => active ? run("update") : open("create")}>Save order</Button>
      <Button size="sm" variant="outline" disabled={busy || !order.length} onClick={() => open("create")}>Save as new</Button>
      <Button size="sm" variant="ghost" disabled={busy || !active} onClick={() => {
        const latest = saves.find((s) => s.id === active?.id); if (latest) requestLoad(latest)
      }}>Reload save</Button>
      <Button size="sm" variant="ghost" disabled={busy || !active} onClick={() => open("rename")}>Rename</Button>
      <Button size="sm" variant="ghost" disabled={busy || !active} onClick={() => open("delete")}>Delete</Button>
    </div>
    <p role="status" className="text-xs text-muted-foreground">
      {busy ? "Saving changes…" : dirty ? "Unsaved changes" : message}
      {active && <> · {active.name} · Updated {new Date(active.updated_at).toLocaleString()}</>}
      {!active && !query.isPending && !saves.length && " · No saved versions for this dataset yet"}
    </p>
    {(error || query.isError) && <div role="alert" className="text-sm text-destructive">
      {error || errorText(query.error)} {query.isError && <Button variant="link" size="xs" onClick={() => void query.refetch()}>Retry loading saves</Button>}
    </div>}
    <Dialog open={action !== null} onOpenChange={(isOpen) => { if (!isOpen && !busy) setAction(null) }}>
      <DialogContent showCloseButton={!busy}>
        <DialogHeader>
          <DialogTitle>{action === "create" ? "Save a new version" : action === "rename" ? "Rename saved version" : action === "delete" ? "Delete saved version?" : "Load saved version?"}</DialogTitle>
          <DialogDescription>
            {action === "delete" ? `Delete “${active?.name}” from saved versions? Your working order will remain available.`
              : action === "load" ? `Loading “${target?.name}” replaces your unsaved edits.`
              : "Give this version a name so you can find it later. Saves are stored on the server for this dataset."}
          </DialogDescription>
        </DialogHeader>
        {(action === "create" || action === "rename") && <Input autoFocus aria-label="Version name" maxLength={100} value={name}
          disabled={busy} onChange={(event) => setName(event.target.value)} onKeyDown={(event) => {
            if (event.key === "Enter" && name.trim() && !busy) run(action)
          }} />}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <DialogFooter>
          <Button variant="outline" disabled={busy} onClick={() => setAction(null)}>Cancel</Button>
          <Button disabled={busy || ((action === "create" || action === "rename") && !name.trim())}
            variant={action === "delete" ? "destructive" : "default"} onClick={() => {
              if (action === "load" && target) load(target)
              else if (action && action !== "load") run(action)
            }}>{action === "delete" ? "Delete version" : action === "load" ? "Load version" : "Save version"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
}
