import { Children, isValidElement, useRef, useState, type ReactNode } from "react"

export type ScanProgress = { completed: number; total: number; failed: number; status: "Searching" | "Scanning" | "Complete" | "Stopped" }

export function QueryMethodology({ items, children }: { items: ReactNode[]; children?: ReactNode }) {
  return <details className="rounded-lg border px-3 py-2 text-xs text-muted-foreground" aria-label="Query methodology">
    <summary className="cursor-pointer font-medium text-foreground">Methodology</summary>
    <ul className="list-disc space-y-1.5 py-2 pl-4">{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
    {children}
  </details>
}

export function QueryToolbar({ children }: { children: ReactNode }) {
  const items = Children.toArray(children)
  const isProgress = (item: ReactNode) => isValidElement(item) && item.type === QueryScanProgress
  return <div role="region" aria-label="Query controls" className="flex min-w-0 items-end gap-2 rounded-lg border bg-muted/20 p-3">
    <div tabIndex={0} aria-label="Query filters and actions" className="flex min-w-0 flex-1 items-end gap-2 overflow-x-auto [&>*]:shrink-0 [&>div]:max-w-xs [&>label]:max-w-56">{items.filter(item => !isProgress(item))}</div>
    {items.filter(isProgress)}
  </div>
}

export function QueryScanProgress({ progress, unit = "players" }: { progress: ScanProgress | null; unit?: string }) {
  if (!progress) return null
  return <span role="status" aria-live="polite" aria-atomic="true" className="inline-flex min-h-9 max-w-[45vw] shrink-0 items-center text-xs tabular-nums text-muted-foreground">
    {progress.status === "Scanning" ? "Searching" : progress.status} · {progress.completed}/{progress.total} {unit}{progress.failed > 0 ? ` · ${progress.failed} need retry` : ""}
  </span>
}

export function useScanProgress() {
  const [progress, setProgress] = useState<ScanProgress | null>(null)
  const pending = useRef(0)
  const begin = (total: number) => setProgress({ completed: 0, total, failed: 0, status: "Searching" })
  const step = (failed = false) => setProgress(value => value && ({ ...value, completed: value.completed + 1, failed: value.failed + Number(failed) }))
  const finish = (stopped = false) => setProgress(value => value && ({ ...value, status: stopped && value.completed < value.total ? "Stopped" : "Complete" }))
  // Automatic/parallel card-target requests form a batch; old cached results never count toward it.
  async function track<T>(request: () => Promise<T>): Promise<T> {
    const first = pending.current++ === 0
    setProgress(value => first ? { completed: 0, total: 1, failed: 0, status: "Searching" } : { ...value!, total: value!.total + 1, status: "Searching" })
    let failed = false
    try { return await request() } catch (error) { failed = true; throw error }
    finally {
      const done = --pending.current === 0
      setProgress(value => value && ({ ...value, completed: value.completed + 1, failed: value.failed + Number(failed), status: done ? "Complete" : "Searching" }))
    }
  }
  return { progress, begin, step, finish, track }
}
