import LZString from "lz-string"

const prefix = "collectables-query-session-v1:"
const databaseName = "collectables-query-cache"
const storeName = "results"
type Cached<T> = { savedAt: number; data: T }
const memory = new Map<string, Cached<unknown>>()
const failed = new Set<string>()
let database: Promise<IDBDatabase> | undefined
let initialization: Promise<void> | undefined
let writes: Promise<unknown> = Promise.resolve()

function openDatabase(): Promise<IDBDatabase> {
  if (database) return database
  database = new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1)
    let abandoned = false
    const fail = () => {
      abandoned = true
      clearTimeout(timer)
      reject(new Error("Query cache is unavailable"))
    }
    // Browser storage problems must not leave the application on a blank screen.
    const timer = setTimeout(fail, 3000)
    request.onupgradeneeded = () => request.result.createObjectStore(storeName)
    request.onsuccess = () => {
      clearTimeout(timer)
      if (abandoned) { request.result.close(); return }
      request.result.onversionchange = () => { request.result.close(); database = undefined }
      resolve(request.result)
    }
    request.onerror = fail
    request.onblocked = fail
  }).catch(error => { database = undefined; throw error })
  return database
}

async function persist(key: string, cached?: Cached<unknown>): Promise<void> {
  const db = await openDatabase()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(storeName, "readwrite")
    transaction.oncomplete = () => resolve()
    transaction.onabort = () => reject(transaction.error)
    transaction.onerror = () => reject(transaction.error)
    const store = transaction.objectStore(storeName)
    if (cached) store.put(cached, key)
    else store.delete(key)
  })
}

function legacyEntry(key: string): Cached<unknown> | undefined {
  try {
    const raw = sessionStorage.getItem(key)
    if (!raw) return
    const json = raw.startsWith("lz:") ? LZString.decompressFromUTF16(raw.slice(3)) : raw
    const cached = JSON.parse(json || "null") as Cached<unknown>
    if (Number.isFinite(cached?.savedAt)) return cached
  } catch { /* Blocked or malformed legacy storage must not prevent loading results. */ }
}

/** Hydrate before rendering query consumers. No listings are stored in Web Storage. */
export function initializeQueryCache(): Promise<void> {
  return initialization ??= (async () => {
    try {
      const db = await openDatabase()
      await new Promise<void>((resolve, reject) => {
        const transaction = db.transaction(storeName, "readonly")
        transaction.oncomplete = () => resolve()
        transaction.onabort = () => reject(transaction.error)
        transaction.onerror = () => reject(transaction.error)
        const request = transaction.objectStore(storeName).openCursor()
        request.onsuccess = () => {
          const cursor = request.result
          if (!cursor) return
          const cached = cursor.value as Cached<unknown>
          if (Number.isFinite(cached?.savedAt) && !memory.has(String(cursor.key))) memory.set(String(cursor.key), cached)
          cursor.continue()
        }
      })
    } catch { /* Searches remain usable when browser database access is blocked. */ }
    // Migrate both old JSON and compressed sessions; delete only after commit.
    try {
      const keys = Array.from({ length: sessionStorage.length }, (_, i) => sessionStorage.key(i))
      for (const key of keys) {
        if (!key?.startsWith(prefix)) continue
        const cached = legacyEntry(key)
        if (!cached) continue
        const current = memory.get(key)
        if (!current || cached.savedAt > current.savedAt) {
          memory.set(key, cached)
          try { await persist(key, cached) } catch { continue }
        }
        sessionStorage.removeItem(key)
      }
    } catch { /* sessionStorage is optional, including when entirely disabled. */ }
  })()
}

export function readQuerySession<T>(scope: readonly unknown[], valid: (data: unknown) => data is T): Cached<T> | undefined {
  const key = prefix + JSON.stringify(scope)
  const cached = memory.get(key) ?? legacyEntry(key)
  return cached && valid(cached.data) ? cached as Cached<T> : undefined
}

/** Persist full results asynchronously; report success only after the transaction commits. */
export function writeQuerySession<T>(scope: readonly unknown[], data: T): Promise<boolean> {
  const key = prefix + JSON.stringify(scope)
  const cached = { savedAt: Date.now(), data }
  memory.set(key, cached)
  // Serialize writes and failed-write cleanup so an older operation cannot replace
  // or delete a newer scan. Memory keeps the latest results even on disk failure.
  const operation = writes.then(async () => {
    try {
      await persist(key, cached)
      failed.delete(key)
      try { sessionStorage.removeItem(key) } catch { /* Optional legacy cleanup. */ }
    } catch {
      failed.add(key)
      try { await persist(key) } catch { /* Storage may be completely blocked. */ }
      try { sessionStorage.removeItem(key) } catch { /* Optional legacy cleanup. */ }
    }
    return failed.size === 0
  })
  writes = operation.catch(() => undefined)
  return operation
}
