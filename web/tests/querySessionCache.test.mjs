import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { IDBFactory, IDBObjectStore } from 'fake-indexeddb'
import LZString from 'lz-string'
import ts from 'typescript'

const source = readFileSync(new URL('../src/modules/collectables/querySessionCache.ts', import.meta.url), 'utf8').replace('"lz-string"', JSON.stringify(import.meta.resolve('lz-string')))
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 } })
const url = `data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`
let moduleId = 0
const reload = async () => {
  const cache = await import(`${url}#${moduleId++}`)
  await cache.initializeQueryCache()
  return cache
}
const valid = value => !!value && Array.isArray(value.rows)
const key = scope => 'collectables-query-session-v1:' + JSON.stringify(scope)
function storage() {
  globalThis.indexedDB = new IDBFactory()
  const entries = new Map()
  globalThis.sessionStorage = {
    get length() { return entries.size },
    key: index => [...entries.keys()][index],
    getItem: key => entries.get(key) ?? null,
    setItem: () => assert.fail('Query results must not be written to sessionStorage'),
    removeItem: key => entries.delete(key),
  }
  globalThis.localStorage = { setItem: () => assert.fail('Query results must not use localStorage') }
  return entries
}

test('results survive reload and browser sessions with query/window isolation', async () => {
  const entries = storage()
  const first = await reload()
  assert.equal(await first.writeQuerySession(['fv45', 24], { rows: [{ price: 100 }] }), true)
  await first.writeQuerySession(['fv45', 120], { rows: [{ price: 200 }] })
  entries.clear()
  const next = await reload()
  assert.deepEqual(next.readQuerySession(['fv45', 24], valid).data.rows, [{ price: 100 }])
  assert.deepEqual(next.readQuerySession(['fv45', 120], valid).data.rows, [{ price: 200 }])
  assert.equal(next.readQuerySession(['top-prospects', 24], valid), undefined)
})

test('overlapping writes persist the newest result, including empty successful scans', async () => {
  storage()
  const cache = await reload()
  await Promise.all([
    cache.writeQuerySession(['fv45', 24], { rows: [{ price: 100 }] }),
    cache.writeQuerySession(['fv45', 24], { rows: [{ price: 200 }] }),
    cache.writeQuerySession(['fv45', 24], { rows: [] }),
  ])
  assert.deepEqual((await reload()).readQuerySession(['fv45', 24], valid).data.rows, [])
})

test('migrates compressed and plain sessions, ignores malformed sessions, prefers newer data', async () => {
  const entries = storage()
  const cache = await reload()
  await cache.writeQuerySession(['fv45', 24], { rows: ['newer'] })
  entries.set(key(['fv45', 24]), JSON.stringify({ savedAt: 1, data: { rows: ['older'] } }))
  entries.set(key(['plain']), JSON.stringify({ savedAt: 1, data: { rows: ['plain'] } }))
  entries.set(key(['compressed']), 'lz:' + LZString.compressToUTF16(JSON.stringify({ savedAt: 2, data: { rows: ['compressed'] } })))
  entries.set(key(['broken']), '{broken')
  const next = await reload()
  for (const name of ['plain', 'compressed']) assert.deepEqual(next.readQuerySession([name], valid).data.rows, [name])
  assert.deepEqual(next.readQuerySession(['fv45', 24], valid).data.rows, ['newer'])
  assert.equal(next.readQuerySession(['broken'], valid), undefined)
  assert.equal(entries.size, 1)
})

test('large results survive reload with session storage completely blocked', async () => {
  storage()
  globalThis.sessionStorage = { get length() { throw new Error('Blocked') }, getItem() { throw new Error('Blocked') }, removeItem() { throw new Error('Blocked') } }
  const cache = await reload()
  const data = { rows: Array.from({ length: 20000 }, (_, i) => ({ item_id: String(i), title: `Prospect ${i} Bowman autograph`, evidence: 'review evidence '.repeat(80) })) }
  assert.ok(JSON.stringify(data).length > 20 * 1024 * 1024)
  assert.equal(await cache.writeQuerySession(['top-prospects', 24], data), true)
  assert.deepEqual((await reload()).readQuerySession(['top-prospects', 24], valid).data, data)
})

test('failed transaction keeps current memory results, removes stale copy, and can recover', async () => {
  storage()
  const cache = await reload()
  await cache.writeQuerySession(['fv45', 24], { rows: ['old'] })
  const put = IDBObjectStore.prototype.put
  IDBObjectStore.prototype.put = function () { this.transaction.abort(); throw new DOMException('Full', 'QuotaExceededError') }
  try {
    assert.equal(await cache.writeQuerySession(['fv45', 24], { rows: ['new'] }), false)
    assert.deepEqual(cache.readQuerySession(['fv45', 24], valid).data.rows, ['new'])
    assert.equal((await reload()).readQuerySession(['fv45', 24], valid), undefined)
  } finally { IDBObjectStore.prototype.put = put }
  assert.equal(await cache.writeQuerySession(['fv45', 24], { rows: ['recovered'] }), true)
  assert.deepEqual((await reload()).readQuerySession(['fv45', 24], valid).data.rows, ['recovered'])
})

test('database denial does not break initialization or search results, migration retains legacy copy', async () => {
  const entries = storage()
  entries.set(key(['old']), JSON.stringify({ savedAt: 1, data: { rows: ['saved'] } }))
  const db = indexedDB
  globalThis.indexedDB = { open() { throw new DOMException('Denied', 'SecurityError') } }
  const cache = await reload()
  assert.equal(entries.size, 1)
  assert.deepEqual(cache.readQuerySession(['old'], valid).data.rows, ['saved'])
  assert.equal(await cache.writeQuerySession(['new'], { rows: ['current'] }), false)
  assert.deepEqual(cache.readQuerySession(['new'], valid).data.rows, ['current'])
  globalThis.indexedDB = db
  assert.equal(await cache.writeQuerySession(['new'], { rows: ['current'] }), true)
})
