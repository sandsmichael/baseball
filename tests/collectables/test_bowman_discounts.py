from datetime import UTC, datetime, timedelta

from bball.collectables import bowman_discounts as market
from bball.storage import DataStore


def listing(id='1', grade=10, **kwargs):
    return dict(item_id=id, title=f'2020 1st Bowman Chrome Pete Crow-Armstrong Auto Refractor /499 PSA {grade}',
                format='fixed', price=100, shipping=5, currency='USD', **kwargs)


def test_grades_and_issues_never_blend():
    low = listing('2', 9)
    low['price'] = 20
    auction = {**listing('3'), 'format': 'auction', 'price': 60}
    result = market.evaluate('Pete Crow-Armstrong', [listing(), low, auction], [{**listing(), 'sold_price': 100, 'sold_at': '2026-01-01T00:00:00+00:00'}, {**low, 'sold_price': 20, 'sold_at': '2026-01-01T00:00:00+00:00'}])
    card = result['rows'][0]
    assert card['fair_value'] == 100
    assert card['delivered_price'] == 65
    assert card['discount_pct'] == 35
    assert card['max_bid'] == 94.99
    assert card['source'] == 'sold'
    assert card['comp_count'] == 1
    assert len(result['valuations']) == 2


def test_sold_preferred_and_auction_not_a_comp():
    auction = {**listing('3'), 'format': 'auction', 'price': 60}
    sale = {**listing('sale'), 'sold_price': 80, 'sold_at': '2026-01-01T00:00:00+00:00'}
    card = market.evaluate('Pete Crow-Armstrong', [listing(), auction], [sale])['rows'][0]
    assert card['fair_value'] == 80
    assert card['source'] == 'sold'
    assert market.evaluate('Pete Crow-Armstrong', [auction], [])['rows'][0]['fair_value'] is None
    auction['shipping'] = None
    card = market.evaluate('Pete Crow-Armstrong', [listing(), auction], [])['rows'][0]
    assert card['discount_pct'] is None and not card['candidate']


def test_reject_wrong_cards_and_auto_grade():
    for suffix in [' lot', ' reprint', ' shimmer', ' PSA DNA', ' BGS 9', ' OC', ' PSA 9', ' purple']:
        assert market.identity({**listing(), 'title': listing()['title'] + suffix}, 'Pete Crow-Armstrong') is None
    for title in ['2020 1st Bowman Pete Crow-Armstrong Auto /499 PSA AUTO 10',
                  '2020 Bowman Pete Crow-Armstrong Auto /499 PSA 10',
                  '2020 1st Bowman Pete Crow-Armstrong Auto /99 PSA 10']:
        assert market.identity({'title': title}, 'Pete Crow-Armstrong') is None
    assert market.identity(listing(grade=8.5), 'Pete Crow-Armstrong')['grade'] == 8.5
    assert market.identity(listing(grade=1), 'Pete Crow-Armstrong')['grade'] == 1


def test_database_preserves_history_and_newer_snapshot(tmp_path):
    store = DataStore(tmp_path)
    now = datetime.now(UTC)
    snapshot = dict(fetched_at=now.isoformat(), rows=[], valuations=[])
    market.save(store, '1', 2026, snapshot, [('asking', listing())])
    old = {**snapshot, 'fetched_at': (now - timedelta(hours=1)).isoformat()}
    market.save(store, '1', 2026, old, [('asking', listing())])
    assert market.read_all(store, 2026)['1'] == snapshot
    with market.database(store) as db:
        assert db.execute('SELECT COUNT(*) FROM observations').fetchone()[0] == 2


def test_asking_prices_never_create_values():
    auction = {**listing('auction'), 'format': 'auction', 'price': 10}
    result = market.evaluate('Pete Crow-Armstrong', [listing(), auction], [])
    assert result['valuations'] == []
    assert result['rows'][0]['fair_value'] is None
    assert not result['rows'][0]['candidate']


def test_reference_recovers_first_mark_and_separates_auto_grade():
    sale = {**listing('sale'), 'sold_price': 100, 'sold_at': '2026-01-01T00:00:00+00:00',
            'year': 2020, 'issue': 'CDAPC', 'verified_identity': {'year': 2020, 'grade': 10, 'issue': 'CDAPC'}}
    auction = {**listing('auction'), 'title': '2020 Bowman Chrome DP Pete Crow-Armstrong Refractor AUTO /499 PSA 10', 'format': 'auction'}
    result = market.evaluate('Pete Crow-Armstrong', [auction], [sale])
    assert result['rows'][0]['fair_value'] == 100
    future = {**sale, 'sold_at': '2099-01-01T00:00:00+00:00'}
    assert market.evaluate('Pete Crow-Armstrong', [], [future])['valuations'] == []


def test_latest_five_sales_and_card_number_conflict():
    sales = [{**listing(str(i)), 'sold_at': f'2026-01-{i:02d}T00:00:00+00:00', 'sold_price': i * 10} for i in range(1, 7)]
    value = market.evaluate('Pete Crow-Armstrong', [], sales, last_sales=5)['valuations'][0]
    assert value['fair_value'] == 40
    assert value['count'] == 5
    assert value['latest_sale'].startswith('2026-01-06')
    assert market.identity({**listing(), 'title': listing()['title'] + ' CDA-OTHER'}, 'Pete Crow-Armstrong', [{'year': 2020, 'issue': 'CDAPC'}]) is None


def test_topps_rc_wording_and_rookie_year_checks():
    ref = {'year': 2024, 'sources': ['https://example.com/rookie-checklist']}
    for words in ['Rookie Card Auto', 'RC AUTO', 'Rookie Autograph', 'RC Autographed']:
        row = {**listing(), 'title': f'2024 Topps Chrome Pete Crow-Armstrong {words} Refractor /499 PSA 9 #RA-PC'}
        ident = market.identity(row, 'Pete Crow-Armstrong', rookie_reference=ref)
        assert ident['card_type'] == 'topps-rookie'
        assert ident['issue'] == 'RAPC'
        assert market.identity({**row, 'title': row['title'].replace('2024', '2025')}, 'Pete Crow-Armstrong', rookie_reference=ref) is not None
    for bad in ['non-RC Auto', 'Rookie Cup Auto', 'RC non-auto', 'RC Auto in person']:
        row = {**listing(), 'title': f'2024 Topps Chrome Pete Crow-Armstrong {bad} /499 PSA 9'}
        assert market.identity(row, 'Pete Crow-Armstrong', rookie_reference=ref) is None
    missing = {**listing(), 'title': 'Topps Chrome Pete Crow-Armstrong RC Auto /499 PSA 9', 'format': 'auction'}
    result = market.evaluate('Pete Crow-Armstrong', [missing], [], rookie_reference=ref)
    assert len(result['rows']) == 1
    assert result['rows'][0]['year'] is None
    assert not result['rows'][0]['card_review']['year_verified']
    missing['specifics'] = {'Year Manufactured': '2024'}
    assert market.evaluate('Pete Crow-Armstrong', [missing], [], rookie_reference=ref)['rows'][0]['card_review']['year_verified']


def test_topps_comps_never_mix_with_bowman_or_other_sets_or_grades():
    def topps(id, set='Chrome', grade=9, price=100):
        return {**listing(id, grade), 'title': f'2024 Topps {set} Pete Crow-Armstrong RC Auto Refractor /499 PSA {grade} #RA-PC', 'sold_price': price, 'sold_at': '2026-01-01T00:00:00+00:00'}
    sales = [topps('chrome'), topps('update', 'Chrome Update', price=400), topps('ten', grade=10, price=500),
             {**listing('bowman',9),'sold_price':999,'sold_at':'2026-01-01T00:00:00+00:00'}]
    auction = {**topps('auction'), 'format': 'auction', 'price':50}
    result = market.evaluate('Pete Crow-Armstrong', [auction], sales, rookie_reference={'year':2024})
    assert len(result['valuations']) == 4
    assert result['rows'][0]['fair_value'] == 100
    assert result['rows'][0]['comp_count'] == 1


def test_price_percentiles_use_same_latest_sales_sample():
    sales = [{**listing(str(i)), 'sold_at': f'2026-01-{i:02d}T00:00:00+00:00', 'sold_price': i * 10} for i in range(1, 7)]
    auction = {**listing('auction'), 'format': 'auction'}
    result = market.evaluate('Pete Crow-Armstrong', [auction], sales, last_sales=5)
    value = result['valuations'][0]
    assert (value['price_p25'], value['fair_value'], value['price_p75']) == (30, 40, 50)
    assert result['rows'][0]['price_p25'] == 30
    assert result['rows'][0]['price_p75'] == 50
    single = market.evaluate('Pete Crow-Armstrong', [], sales[:1])['valuations'][0]
    assert single['price_p25'] == single['fair_value'] == single['price_p75'] == 10
    pair = market.evaluate('Pete Crow-Armstrong', [], sales[:2])['valuations'][0]
    assert (pair['price_p25'], pair['fair_value'], pair['price_p75']) == (12.5, 15, 17.5)
    missing = market.evaluate('Pete Crow-Armstrong', [auction], [])['rows'][0]
    assert missing['price_p25'] is None and missing['price_p75'] is None


def test_unknown_shipping_does_not_block_discount():
    sale = {**listing('sale'), 'sold_price': 100, 'sold_at': '2026-01-01T00:00:00+00:00'}
    for shipping in [None, -1, float('nan')]:
        auction = {**listing('auction'), 'format': 'auction', 'price': 60, 'shipping': shipping}
        card = market.evaluate('Pete Crow-Armstrong', [auction], [sale])['rows'][0]
        assert card['candidate'] and card['discount_pct'] == 40
        assert card['comparison_price'] == 60 and card['delivered_price'] is None
        assert not card['shipping_included'] and card['max_bid'] == 99.99


def test_rookie_year_or_verified_logo_and_plus_one_warning():
    from bball.collectables.rookie_review import review_listing
    row = dict(item_id='rc', title='2025 Topps Chrome Jane Doe RC Auto /499 PSA 9', image_url='https://example.com/card.jpg')
    reference = {'year': 2024}
    review = review_listing(row, reference)
    assert review['status'] == 'passed' and review['year_warning']
    assert not review['rookie_eligible'] and not review['rc_logo_verified']
    logo = dict(item_id='rc', image_url=row['image_url'], confirmed=True)
    review = review_listing({**row, 'rc_logo_review': logo}, reference)
    assert review['rookie_eligible'] and review['rc_logo_verified'] and not review['year_warning']
    assert not review['year_verified']  # Logo evidence does not rewrite the year.
    assert not review_listing({**row, 'rc_logo_review': {**logo, 'image_url': 'changed'}}, reference)['rc_logo_verified']
    assert not review_listing({**row, 'rc_logo_review': {**logo, 'confirmed': False}}, reference)['rc_logo_verified']
    other = review_listing({**row, 'title': row['title'].replace('2025', '2026')}, reference)
    assert not other['year_warning'] and not other['rookie_eligible']
    matched = review_listing({**row, 'title': row['title'].replace('2025', '2024')}, reference)
    assert matched['rookie_eligible'] and matched['year_verified']


def test_numbered_variations_and_grades_have_independent_comps():
    sold=[];active=[]
    for serial,parallel in [(499,'Refractor'),(250,'Purple Refractor'),(299,'Purple Refractor'),(250,'Purple Wave Refractor')]:
        for grade in (9,10):
            uid=f'{serial}-{parallel}-{grade}'
            row={**listing(uid,grade),'title':f'2020 1st Bowman Chrome Pete Crow-Armstrong Auto {parallel} /{serial} PSA {grade} CDA-PC'}
            sold.append({**row,'sold_price':serial+grade,'sold_at':'2026-01-01T00:00:00+00:00'})
            active.append({**row,'item_id':'auction-'+uid,'format':'auction'})
    result=market.evaluate('Pete Crow-Armstrong',active,sold)
    assert len(result['valuations'])==8 and len(result['rows'])==8
    for row in result['rows']:
        assert row['comp_count']==1
        assert row['fair_value']==row['serial']+row['grade']
    unknown={**active[0],'title':'2020 1st Bowman Chrome Pete Crow-Armstrong Auto /250 PSA 9 CDA-PC'}
    row=market.evaluate('Pete Crow-Armstrong',[unknown],sold)['rows'][0]
    assert row['parallel']=='unspecified' and row['fair_value'] is None


def test_topps_serials_do_not_share_issue_recovery_or_prices():
    sold=[]
    for serial in (250,299,499):
        sold.append({**listing(str(serial),9),'title':f'2024 Topps Chrome Pete Crow-Armstrong RC Auto Purple Refractor /{serial} PSA 9 RA-PC','sold_price':serial,'sold_at':'2026-01-01T00:00:00+00:00'})
    active=[{**r,'item_id':'a'+r['item_id'],'format':'auction'} for r in sold]
    result=market.evaluate('Pete Crow-Armstrong',active,sold,rookie_reference={'year':2024})
    assert len(result['valuations'])==3
    assert all(r['fair_value']==r['serial'] and r['comp_count']==1 for r in result['rows'])
