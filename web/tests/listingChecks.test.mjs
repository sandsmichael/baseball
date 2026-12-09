import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'
const source = readFileSync(new URL('../src/modules/collectables/listingChecks.ts', import.meta.url), 'utf8').replace('import { auctionSerials, mlbAuctionSerials, type ListingFilters } from "./queryScatterData"', 'const auctionSerials = [499, 299, 250, 99]; const mlbAuctionSerials = [499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1]')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 } })
const { listingChecks, reviewedListing, passesListingChecks } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
const now = Date.parse('2026-11-23T12:00:00Z')
const filters = { profile: 'topps', cosmic: false, auctions: true, grade: 'all', hours: 24, now }
const row = { title: '2024 Jane Doe Topps RC Auto refractor /99', serial: 99, price: 20, currency: 'USD', format: 'auction', end_time: new Date(now + 3600000).toISOString(), review: { expected_year: 2024, listing_year: 2024, year_verified: true, sources: [] } }
test('Topps all-green requires correct player, rookie year, numbered refractor and auction', () => {
  assert(passesListingChecks(row, 'Jane Doe', filters))
  for (const change of [{serial: null}, {title: '2024 Jane Doe Topps non-rookie refractor /99'}, {format: 'fixed'}, {review: {...row.review, year_verified: false}}, {review: {...row.review, listing_year: 2025}}, {price: 0}]) assert(!passesListingChecks({...row, ...change}, 'Jane Doe', filters))
  assert(!passesListingChecks(row, 'John Doe', filters))
})
test('old cache remains visible but cannot pass the rookie-year check', () => {
  const { review, ...cached } = row
  const normalized = reviewedListing(cached)
  assert.equal(listingChecks(normalized, 'Jane Doe', filters).find(check => check.label === 'Rookie year / RC logo').passed, false)
})
test('watchlists reuse common checks without unrelated rookie restrictions', () => {
  const basic = reviewedListing({title: 'Jane Doe base card', price: 10, currency: 'USD', format: 'fixed'})
  assert(passesListingChecks(basic, 'Jane Doe', {...filters, profile: 'player-watchlist', auctions: false}))
  assert(!passesListingChecks(basic, 'Jane Doe', {...filters, profile: 'card-watchlist', auctions: false}))
  basic.review.checks = [{ label: 'Saved query match', passed: true }, { label: 'Saved condition', passed: false }]
  assert(!passesListingChecks(basic, 'Jane Doe', {...filters, profile: 'card-watchlist', auctions: false}))
})
test('rookie year +1 warns, verified RC logo passes, other years stay red', () => {
  const checkFor = review => listingChecks({...row, review}, 'Jane Doe', filters).find(c => c.label.startsWith('Rookie year'))
  const nextYear = {...row.review, listing_year: 2025, year_verified: false}
  assert.equal(checkFor(nextYear).warning, true)
  assert.equal(checkFor(nextYear).passed, false)
  assert.equal(checkFor({...nextYear, rc_logo_verified: true}).passed, true)
  assert.equal(checkFor({...nextYear, rc_logo_verified: true}).warning, false)
  assert.equal(checkFor({...nextYear, listing_year: 2026}).warning, false)
  assert.equal(checkFor({...nextYear, listing_year: 2026}).passed, false)
})

test('MLB Bowman missing year evidence warns but retains matching active auctions', () => {
  const scope = {...filters, profile: 'bowman-war'}
  const card = {...row, title: '2020 Jane Doe 1st Bowman Chrome Auto Refractor /99', review: {...row.review, expected_year: null, listing_year: 2020, year_verified: false}}
  const year = listingChecks(card, 'Jane Doe', scope).find(c => c.label.startsWith('1st Bowman year'))
  assert.equal(year.warning, true)
  assert.equal(year.passed, false)
  assert(passesListingChecks(card, 'Jane Doe', scope))
  assert(passesListingChecks({...card, review: {...card.review, listing_year: null}}, 'Jane Doe', scope))
  for (const change of [
    {review: {...card.review, expected_year: 2019}},
    {title: card.title.replace('1st ', '')},
    {title: card.title.replace('Auto', 'non-auto')},
    {format: 'fixed'}, {price: 0},
    {end_time: new Date(now - 1000).toISOString()},
  ]) assert(!passesListingChecks({...card, ...change}, 'Jane Doe', scope))
  const verified = {...card, review: {...card.review, expected_year: 2020, year_verified: true}}
  const passed = listingChecks(verified, 'Jane Doe', scope).find(c => c.label==='1st Bowman year')
  assert.equal(passed.passed, true)
  assert.equal(passed.warning, false)
})


test('Topps auction autograph requirement rejects base cards and misleading auto text', () => {
  for (const text of ['Auto', 'Autograph', 'Autographed', 'Autos', 'Autographs']) {
    assert(passesListingChecks({...row, title: `2024 Jane Doe Topps RC ${text} refractor /99`}, 'Jane Doe', filters))
  }
  for (const text of ['', 'non-auto', 'no autograph', 'Auto in person']) {
    assert(!passesListingChecks({...row, title: `2024 Jane Doe Topps RC ${text} refractor /99`}, 'Jane Doe', filters))
  }
})

test('both MLB auction profiles accept only the selected print runs', () => {
  for (const profile of ['topps', 'bowman-war']) {
    const title = profile === 'topps' ? '2024 Jane Doe Topps RC Auto Refractor' : '2024 Jane Doe 1st Bowman Auto Refractor'
    for (const serial of [499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1, 150, 399, 100, 30, 15, 3, 2]) {
      assert.equal(passesListingChecks({...row, title: title + ' /' + serial, serial}, 'Jane Doe', {...filters, profile}), [499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1].includes(serial))
    }
  }
})
