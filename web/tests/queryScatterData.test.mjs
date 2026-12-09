import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/modules/collectables/queryScatterData.ts', import.meta.url), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 } })
const { filterQueryListings, queryPricePoints, latestPricing, auctionSerialMedians } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)

const now = Date.parse('2026-11-17T12:00:00Z')
const filters = { cosmic: false, auctions: false, grade: 'all', hours: 24, now }
const listing = (item_id, price, extra = {}) => ({ item_id, price, currency: 'USD', title: '1st Bowman Auto Refractor /499', serial: 499, format: 'fixed', is_499: true, price_grade: 'raw', ...extra })
const price = (median, count = 1) => ({ median, count })
const snapshot = extra => ({ as_of: '2026-11-17T12:00:00Z', possibly_truncated: false, raw: price(20, 2), psa9: price(100), psa10: price(null, 0), ...extra })
const result = pricing => ({ player: { prospect_id: 'one', Name: 'One', overall_rank: 250, FV: '45+' }, pricing })

test('listing filters retain the T200 /499 requirement and selected grade', () => {
  const rows = [listing('a', 10), listing('b', 50, { price_grade: 'psa10' }), listing('c', 100, { price_grade: 'psa10', is_499: false })]
  assert.deepEqual(filterQueryListings(rows, { ...filters, grade: 'psa10' }).map(row => row.item_id), ['b'])
})

test('auction windows include five days and no limit while requiring numbered refractors', () => {
  const rows = [listing('fixed', 1), ...[-1, 1, 25, 119, 120, 121].map(hours => listing(String(hours), 10, { format: 'auction', end_time: new Date(now + hours * 3600_000).toISOString() })),
    listing('unnumbered', 10, { serial: null, format: 'auction', end_time: new Date(now + 3600_000).toISOString() })]
  assert.deepEqual(filterQueryListings(rows, { ...filters, auctions: true }).map(row => row.item_id), ['1'])
  assert.deepEqual(filterQueryListings(rows, { ...filters, auctions: true, hours: 120 }).map(row => row.item_id), ['1', '25', '119'])
  assert.deepEqual(filterQueryListings(rows, { ...filters, auctions: true, hours: 0 }).map(row => row.item_id), ['1', '25', '119', '120', '121'])
})

test('saved medians plot without session listings, retaining grade, count, and snapshot date', () => {
  const saved = snapshot({ possibly_truncated: true })
  const points = queryPricePoints([result(saved)], false)
  assert.deepEqual(points.map(point => [point.bucket, point.y, point.count]), [['raw', 20, 2], ['psa9', 100, 1]])
  assert.equal(points[0].overall_rank, 250)
  assert.equal(points[0].FV, '45+')
  assert.equal(points[0].fetchedAt, saved.as_of)
  assert.equal(points[0].truncated, true)
  assert.deepEqual(queryPricePoints([result(saved)], false, 'psa9').map(point => point.y), [100])
})

test('new scans replace saved prices, including empty observations; failed scans preserve saved data', () => {
  const saved = snapshot({})
  const rescanned = snapshot({ as_of: '2026-11-18T12:00:00Z', raw: price(45) })
  assert.equal(latestPricing(saved, rescanned), rescanned)
  assert.equal(latestPricing(rescanned, saved), rescanned)
  assert.equal(latestPricing(undefined, null, saved), saved)
  assert.deepEqual(queryPricePoints([result(latestPricing(rescanned, saved))], false, 'raw').map(point => point.y), [45])
  const empty = snapshot({ as_of: '2026-11-19T12:00:00Z', raw: price(null, 0), psa9: price(null, 0) })
  assert.equal(latestPricing(saved, empty), empty)
  assert.deepEqual(queryPricePoints([result(latestPricing(saved, empty))], false), [])
})

test('missing or invalid saved prices never become zero-valued points', () => {
  assert.deepEqual(queryPricePoints([result(undefined), result(snapshot({ raw: price(null, 0), psa9: price(NaN), psa10: price(-5) }))], false), [])
  assert.deepEqual(queryPricePoints([result(snapshot({ raw: price(0), psa9: price(Infinity), psa10: price(100, 0) }))], false), [])
  assert.deepEqual(queryPricePoints([], false), [])
})

test('Cosmic plots every saved serial independently, without mixing in Bowman grade medians', () => {
  const saved = snapshot({ serials: { '299': price(20, 2), '99': price(90), '50': price(null, 0), '1': price(1500) } })
  const points = queryPricePoints([result(saved)], true)
  assert.deepEqual(Object.fromEntries(points.map(point => [point.bucket, point.y])), { '299': 20, '99': 90, '1': 1500 })
  assert.deepEqual(queryPricePoints([result(snapshot({}))], true), [])
})


test('auction matrix groups only the four requested serials and deduplicates priced bids', () => {
  const bid = (id, serial, amount, extra = {}) => listing(id, amount, { serial, title: `1st Bowman Auto Refractor /${serial}`, format: 'auction', end_time: new Date(now + 3600_000).toISOString(), ...extra })
  const rows = [bid('a', 499, 10), bid('b', 499, 30), bid('a', 499, 10),
    bid('c', 299, 70), bid('d', 250, 150), bid('e', 99, 300), bid('f', 99, 400), bid('g', 99, 900),
    bid('other', 50, 9999), bid('foreign', 499, 500, { currency: 'EUR' }),
    bid('zero', 499, 0), bid('missing', 499, null), bid('invalid', 499, NaN)]
  assert.deepEqual(auctionSerialMedians(rows, filters), {
    499: { median: 20, count: 2 }, 299: { median: 70, count: 1 },
    250: { median: 150, count: 1 }, 99: { median: 400, count: 3 },
  })
})

test('auction matrix respects grades, expiry and ending window, and represents empty groups as null', () => {
  const rows = [listing('raw', 10, { format: 'auction', end_time: new Date(now + 3600_000).toISOString() }),
    listing('psa9', 90, { price_grade: 'psa9', format: 'auction', end_time: new Date(now + 3600_000).toISOString() }),
    listing('late', 200, { format: 'auction', end_time: new Date(now + 72 * 3600_000).toISOString() }),
    listing('fixed', 999), listing('expired', 999, { format: 'auction', end_time: new Date(now - 1).toISOString() })]
  assert.deepEqual(auctionSerialMedians(rows, filters)[499], { median: 50, count: 2 })
  assert.deepEqual(auctionSerialMedians(rows, { ...filters, grade: 'psa9' })[499], { median: 90, count: 1 })
  assert.deepEqual(auctionSerialMedians(rows, { ...filters, hours: 120 })[499], { median: 90, count: 3 })
  assert.deepEqual(auctionSerialMedians(rows, { ...filters, now: now + 2 * 3600_000 })[499], { median: null, count: 0 })
  assert.ok(Object.values(auctionSerialMedians([], filters)).every(price => price.median === null && price.count === 0))
})


test('Topps auction medians use every requested print run and combine grades unless filtered', () => {
  const end_time = new Date(now + 3600000).toISOString()
  const rows = [listing('raw50', 20, { serial: 50, format: 'auction', end_time }), listing('psa50', 100, { serial: 50, price_grade: 'psa10', format: 'auction', end_time }), listing('raw99', 35, { serial: 99, format: 'auction', end_time })]
  const topps = { ...filters, profile: 'topps', auctions: true }
  assert.deepEqual(auctionSerialMedians([...rows, rows[0]], topps, [99, 50, 25]), {99: {median: 35, count: 1}, 50: {median: 60, count: 2}, 25: {median: null, count: 0}})
  assert.equal(auctionSerialMedians(rows, {...topps, grade: 'psa10'}, [50])[50].median, 100)
  assert.equal(auctionSerialMedians(rows, {...topps, now: now + 7200000}, [50])[50].count, 0)
})
