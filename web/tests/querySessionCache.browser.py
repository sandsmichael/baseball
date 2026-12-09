"""Exercise large result persistence and blocked storage with mocked listings (no paid scans)."""
import json
from datetime import UTC, datetime
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch()
    for scenario in ('full-session', 'blocked-session', 'blocked-database'):
        context = browser.new_context(viewport={'width': 1500, 'height': 1000})
        if scenario == 'full-session':
            context.add_init_script("""try { for(let i=0;i<10;i++) sessionStorage.setItem('unrelated-'+i, 'x'.repeat(1024*1024)); } catch {}""")
        elif scenario == 'blocked-session':
            context.add_init_script("Object.defineProperty(window, 'sessionStorage', { get() { throw new DOMException('Blocked', 'SecurityError') } })")
        else:
            context.add_init_script("Object.defineProperty(window, 'indexedDB', { get() { throw new DOMException('Blocked', 'SecurityError') } })")
        page = context.new_page()
        errors, scans = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        count = 20000 if scenario == 'full-session' else 10
        rows = [dict(item_id=str(i), title=f'2025 Jane Doe 1st Bowman Chrome autograph refractor /99 {i}', price=100, currency='USD', price_grade='raw', format='fixed', serial=99, review=dict(expected_year=2025, listing_year=2025, year_verified=True, evidence=['Verified card year and player name'] * 40, checks=[dict(label='Player match', passed=True)])) for i in range(count)]
        result = dict(rows=rows, expected_year=2025, pricing=dict(raw=dict(median=100, count=count), as_of=datetime.now(UTC).isoformat()), review_summary=dict(candidates=count, passed=count, rejected=0, unverified=0, unavailable=0, reasons={}), fetched_at=datetime.now(UTC).isoformat(), possibly_truncated=False)
        if scenario == 'full-session':
            assert len(json.dumps(result)) > 20 * 1024 * 1024
        def route_api(route):
            url = route.request.url
            if '/prospect-cards/a' in url:
                scans.append(url)
                response = result
            elif '/prospect-cards' in url:
                response = dict(season=2026, rows=[dict(prospect_id='a', Name='Jane Doe', Team='SEA', Pos='SS', FV='50', overall_rank=1)])
            else:
                response = {'rows': []}
            route.fulfill(json=response)
        context.route('**/api/**', route_api)
        page.goto('http://127.0.0.1:5180/collectables/queries?query=top-prospects')
        page.get_by_role('button', name='Search listings', exact=True).click()
        expect(page.get_by_role('cell', name='$100', exact=True)).to_be_visible(timeout=60000)
        warning = page.get_by_text('Results loaded, but browser storage could not save them.', exact=False)
        if scenario == 'blocked-database':
            expect(warning).to_be_visible()
            expect(page.get_by_role('button', name='Search listings', exact=True)).to_be_enabled()
        else:
            page.wait_for_function("""() => new Promise(resolve => {
                const open = indexedDB.open('collectables-query-cache', 1);
                open.onsuccess = () => {
                    const db = open.result;
                    const tx = db.transaction('results');
                    const request = tx.objectStore('results').get('collectables-query-session-v1:["top-prospects",24]');
                    request.onsuccess = () => resolve(request.result?.data?.results?.a?.rows?.length > 0);
                    tx.oncomplete = () => db.close();
                };
            })""", timeout=60000)
            expect(warning).to_have_count(0)
            read_saved_at = """() => new Promise(resolve => {
                const open = indexedDB.open('collectables-query-cache', 1);
                open.onsuccess = () => {
                    const db = open.result;
                    const tx = db.transaction('results');
                    const request = tx.objectStore('results').get('collectables-query-session-v1:["top-prospects",24]');
                    request.onsuccess = () => resolve(request.result.savedAt);
                    tx.oncomplete = () => db.close();
                };
            })"""
            saved_at = page.evaluate(read_saved_at)
            page.reload()
            expect(page.get_by_role('cell', name='$100', exact=True)).to_be_visible(timeout=60000)
            assert len(scans) == 1, 'Reload must restore results without a new scan'
            assert page.evaluate(read_saved_at) == saved_at, 'Viewing results must not rewrite the saved scan'
            if scenario == 'full-session':
                page.screenshot(path='/tmp/bowman-indexeddb-desktop.png')
                page.set_viewport_size({'width': 390, 'height': 844})
                page.screenshot(path='/tmp/bowman-indexeddb-mobile.png')
                # A new tab has no session copy but can restore the browser database.
                second = context.new_page()
                second.goto('http://127.0.0.1:5180/collectables/queries?query=top-prospects')
                expect(second.get_by_role('cell', name='$100', exact=True)).to_be_visible(timeout=60000)
                assert len(scans) == 1
        assert not errors, errors
        print(f'{scenario}: passed ({count} listings)')
        context.close()
    browser.close()
