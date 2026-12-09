"""Mock eBay responses: no external scans or watchlist mutations."""
import json
from datetime import UTC, datetime, timedelta
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1500, 'height': 1100})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    player = dict(prospect_id='a', Name='Jane Doe', Team='SEA', Pos='SS', FV='50', Hit='40 / 60', overall_rank=1, WAR=6.2, leaderboard_kind='batting')
    scans = []
    def route_api(route):
        url = route.request.url
        if '/watchlists' in url:
            result = {'rows': [dict(id='prospects', name='Prospect Watchlist', kind='prospects'), dict(id='cards', name='Card Watchlist', kind='cards')]}
        elif '/queue/value' in url:
            result = {}
        elif '/player-watchlist/a' in url or '/topps-auctions/a' in url or '/queue/scan' in url or '/prospect-auctions/a' in url:
            scans.append(url)
            result = dict(review_summary=dict(candidates=2, passed=2, rejected=0, unverified=1, unavailable=0, reasons={}), rows=[dict(item_id=str(i), title=f'2024 Jane Doe Topps RC refractor /99 card {i}', serial=99, is_499=False, review=dict(year_verified=i == 1, expected_year=2024, listing_year=2024 if i == 1 else None, sources=[], evidence=[], method='Fixture', checks=[dict(label='Saved query match', passed=True), dict(label='Saved condition', passed=i == 1)]), seller=f'Seller {i}', price=50*i, currency='USD', shipping=5, format='auction', end_time=(datetime.now(UTC)+timedelta(hours=2)).isoformat(), price_grade='psa10' if i == 1 else 'raw') for i in (1, 2)], fetched_at=datetime.now(UTC).isoformat(), possibly_truncated=False)
        else:
            result = dict(review_summary=dict(candidates=2, passed=2, rejected=0, unverified=1, unavailable=0, reasons={}), rows=[player], season=2026, min_pa=400, min_ip=100)
        route.fulfill(json=result)
    page.route('**/api/**', route_api)
    page.goto('http://127.0.0.1:5180/collectables/queries?query=player-watchlist')
    region = page.get_by_role('region', name='Sortable query results')
    expect(region.get_by_role('button', name='Expand Jane Doe')).to_be_visible()
    expect(region.get_by_role('button', name='Hit', exact=True)).to_be_visible()
    expect(region.get_by_role('button', name='PSA 10', exact=True)).to_be_visible()
    page.get_by_role('button', name='Search listings', exact=True).click()
    expect(region.get_by_text('Scanned', exact=True)).to_be_visible()
    region.get_by_role('button', name='Expand Jane Doe').click()
    expect(region.locator('article')).to_have_count(2)
    expect(region.get_by_text('Seller: Seller 1', exact=True)).to_be_visible()
    expect(region.get_by_text('Seller: Seller 2', exact=True)).to_be_visible()
    page.get_by_label('Grade', exact=True).select_option('psa10')
    expect(region.locator('article')).to_have_count(1)
    page.reload()
    expect(region.get_by_text('Scanned', exact=True)).to_be_visible()
    assert len(scans) == 1, 'Reload should reuse session results'
    page.get_by_label('Watchlist', exact=True).select_option('cards')
    expect(region.get_by_text('Not scanned', exact=True)).to_be_visible()
    page.goto('http://127.0.0.1:5180/collectables/queries?query=topps-war-auctions&hours=6')
    expect(page.get_by_text('Auctions Only - Topps Rookie RC Ref WAR B100-P25', exact=True)).to_be_visible()
    expect(region.get_by_role('button', name='WAR', exact=True)).to_be_visible()
    expect(page.get_by_label('Ending within', exact=True)).to_contain_text('6 hours')
    page.get_by_role('button', name='Search listings', exact=True).click()
    expect(region.get_by_text('Scanned', exact=True)).to_be_visible()
    assert 'hours=6' in scans[-1]
    expect(region.get_by_role('button', name='/99', exact=True)).to_be_visible()
    expect(region.get_by_role('button', name='PSA 10', exact=True)).to_have_count(0)
    expect(region.get_by_text('$75.00', exact=True)).to_be_visible()
    page.get_by_label('Grade', exact=True).select_option('psa10')
    expect(region.get_by_text('$50.00', exact=True)).to_be_visible()
    page.get_by_label('Grade', exact=True).select_option('all')
    region.get_by_role('button', name='Expand Jane Doe').click()
    expect(region.locator('article')).to_have_count(2)
    expect(region.get_by_label('Listing requirements')).to_have_count(2)
    expect(region.get_by_text('Pass: Rookie year match', exact=True)).to_be_visible()
    expect(region.get_by_text('Fail: Rookie year match', exact=True)).to_be_visible()
    expect(region.get_by_text('Pass: Numbered refractor', exact=True)).to_have_count(2)
    page.get_by_role('checkbox', name='Active listings only').check()
    expect(region.get_by_role('button', name='Collapse Jane Doe')).to_be_visible()
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile overflow'
    page.screenshot(path='/tmp/abner-topps-auctions.png', full_page=True)
    page.evaluate('localStorage.setItem("collectables-queue-v1", JSON.stringify([{id:"card",q:"Jane Doe",expected_value:100,condition:"query",enabled:true}]))')
    page.goto('http://127.0.0.1:5180/collectables/queries?query=card-watchlist')
    region.get_by_role('button', name='Expand Jane Doe', exact=True).click()
    expect(region.get_by_label('Listing requirements')).to_have_count(2)
    expect(region.get_by_text('Pass: Saved condition', exact=True)).to_be_visible()
    expect(region.get_by_text('Fail: Saved condition', exact=True)).to_be_visible()
    expect(region.get_by_text('Pass: Rookie year match', exact=True)).to_have_count(0)
    page.goto('http://127.0.0.1:5180/collectables/queries?query=fv45&hours=6')
    page.get_by_role('button', name='Search listings for 1 player', exact=True).click()
    expect(page.get_by_text('1 / 1 players checked', exact=False)).to_be_visible()
    region.get_by_role('button', name='Expand Jane Doe', exact=True).click()
    expect(region.get_by_label('Listing requirements')).to_have_count(2)
    expect(region.get_by_text('Fail: 1st Bowman', exact=True)).to_have_count(2)
    expect(region.get_by_text('Pass: Year match', exact=True)).to_be_visible()
    assert not errors, errors
    browser.close()
print('PASS: both queries, player grouping, all sellers, grade filters, watchlist selection, auction window, session reload, mobile layout')
