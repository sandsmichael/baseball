"""Chart presets change all dimensions atomically and preserve manual edits."""
from playwright.sync_api import sync_playwright, expect
from urllib.parse import urlparse, parse_qs
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width':1400,'height':1000})
    errors=[]
    page.on('pageerror', lambda error: errors.append(str(error)))
    keys={'pa':('PA','int'),'bip':('BIP','int'),'est_woba':('xwOBA','rate'),'woba':('wOBA','rate'),'est_ba':('xBA','rate'),'ba':('AVG','rate'),'avg_bat_speed':('Bat Speed','dec1'),'brl_percent':('Barrel%','pct'),'ev95percent':('HardHit%','pct'),'whiff_per_swing':('Whiff%','pct'),'squared_up_per_swing':('SqUp/Sw%','pct'),'blast_per_swing':('Blast/Sw%','pct'),'avg_hit_speed':('EV','dec1'),'avg_hit_angle':('LA','dec1'),'era':('ERA','dec2'),'xera':('xERA','dec2'),'ff_avg_speed':('FF mph','dec1')}
    def api(route):
        if '/seasons' in route.request.url:
            route.fulfill(json={'default':2026,'current':2026,'statcast_first':2015,'first':1871})
            return
        rows=[dict(Name='Player '+str(i), mlbam_id=i, **{key:(75+i if key=='avg_bat_speed' else 100+i*100 if key in ['pa','bip'] else .1+i*.02) for key in keys}) for i in (1,2,3)]
        rows[2]['pa']=None # Missing value retains a point.
        if 'season=2020' in route.request.url:
            for row in rows: row['avg_bat_speed']=None
        route.fulfill(json={'season':2020 if 'season=2020' in route.request.url else 2026,'rows':rows,'columns':[{'key':'Name','label':'Name','format':'str'},*[dict(key=key,label=label,format=fmt) for key,(label,fmt) in keys.items()]]})
    page.route('**/api/**',api)
    page.goto('http://127.0.0.1:5180/research/statcast?min=150&season=2026')
    preset=page.get_by_label('Chart preset',exact=True)
    expect(preset).to_have_value('woba')
    expect(page.locator('.recharts-scatter-symbol')).to_have_count(3)
    preset.select_option('bat-speed')
    params=parse_qs(urlparse(page.url).query)
    assert params['x']==['avg_bat_speed'] and params['y']==['brl_percent'] and params['value']==['bip']
    assert params['min']==['150'] and params['season']==['2026']
    expect(page.get_by_label('X axis')).to_contain_text('Bat Speed')
    expect(page.get_by_label('Y axis')).to_contain_text('Barrel%')
    expect(page.get_by_label('Bubble value')).to_contain_text('BIP')
    page.get_by_label('Bubble value').click()
    page.get_by_role('option',name='Uniform size',exact=True).click()
    expect(preset).to_have_value('custom')
    page.reload()
    expect(page.get_by_label('Bubble value')).to_contain_text('Uniform size')
    page.get_by_role('tab',name='Pitching',exact=True).click()
    expect(preset).to_have_value('woba')
    preset.select_option('era')
    expect(page.locator('.recharts-reference-line')).to_have_count(1)
    assert parse_qs(urlparse(page.url).query)['x']==['xera']
    page.goto('http://127.0.0.1:5180/research/statcast?season=2020')
    expect(preset.locator('option[value="bat-speed"]')).to_have_attribute("disabled", "")
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    browser.close()
print('PASS: presets, atomic URLs, value sizing, manual edits/reload, pitcher presets, equality line, unavailable data, mobile')
