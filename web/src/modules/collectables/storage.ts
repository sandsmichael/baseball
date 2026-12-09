/** Remove retired fictional snapshots while retaining users' live data and searches. */
export function clearSampleData() {
  for (const key of ["collectables-watchlist-v1", "collectables-queue-v1"]) {
    try {
      const raw = localStorage.getItem(key)
      if (!raw) continue
      const saved: unknown = JSON.parse(raw)
      if (!Array.isArray(saved)) continue
      const cleaned = saved.filter(entry => entry?.mode !== "sample" && !entry?.listing?.item_id?.startsWith("sample-")).map(entry => {
        if (!entry?.estimates) return entry
        const estimates = Object.fromEntries(Object.entries(entry.estimates).filter(([mode, value]) => mode !== "sample" && (value as { source?: string } | null)?.source !== "sample"))
        return { ...entry, estimates }
      })
      if (JSON.stringify(cleaned) !== raw) localStorage.setItem(key, JSON.stringify(cleaned))
    } catch { /* Storage may be unavailable; live pages still work. */ }
  }
}
