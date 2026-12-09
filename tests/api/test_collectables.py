import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from api.routers import collectables
from bball.collectables.ebay import EbayAccessError, EbayError

client = TestClient(create_app())


def test_sample_mode_is_rejected(monkeypatch):
    monkeypatch.setattr(collectables.Ebay, 'search', lambda *a, **kw: (_ for _ in ()).throw(AssertionError()))
    assert client.get('/api/collectables/search?mode=sample').status_code == 422
    for endpoint in ('scan', 'value'):
        assert client.post(f'/api/collectables/queue/{endpoint}', json={'q': 'Ohtani', 'mode': 'sample'}).status_code == 422


def test_filters_and_validation():
    for params in ({'min_price': 50, 'max_price': 10}, {'limit': 999}, {'grade': 11}, {'mode': 'invalid'}):
        assert client.get('/api/collectables/search', params=params).status_code == 422


def test_live_serialization_and_filter_forwarding(monkeypatch):
    def search(self, query, **kwargs):
        assert query == 'Ohtani'
        assert kwargs['aspects'] == {'Sport': 'Baseball'}
        assert kwargs['grader'] == 'PSA'
        assert kwargs['max_price'] == 100
        return pd.DataFrame([{'item_id': 'real', 'price': float('nan'), 'end_time': pd.Timestamp('2026-11-01', tz='UTC')}])
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    response = client.get('/api/collectables/search?q=Ohtani&grader=PSA&max_price=100')
    assert response.status_code == 200
    assert response.json()['mode'] == 'live'
    assert response.json()['rows'][0]['price'] is None


def test_live_failure_does_not_return_samples_or_expose_upstream_details(monkeypatch):
    for error, status in ((EbayAccessError('private detail'), 503), (EbayError('private detail'), 502)):
        def fail(*args, **kwargs):
            raise error
        monkeypatch.setattr(collectables.Ebay, 'search', fail)
        response = client.get('/api/collectables/search?mode=live')
        assert response.status_code == status
        assert 'private detail' not in response.text
        assert 'rows' not in response.json()


def test_queue_scan_targets_and_shipping(monkeypatch):
    def search(self, query, **kwargs):
        assert query == 'sebastian walcott 1st bowman auto /499'
        assert kwargs['limit'] == 10000
        assert 'max_price' not in kwargs  # Show all matches, even above budget.
        return pd.DataFrame([
            dict(item_id='deal', price=70, shipping=10, currency='USD', format='fixed'),
            dict(item_id='shipping-over-budget', price=75, shipping=20, currency='USD', format='fixed'),
            dict(item_id='unknown-shipping', price=50, shipping=None, currency='USD', format='fixed'),
            dict(item_id='foreign', price=10, shipping=0, currency='EUR', format='fixed'),
            dict(item_id='auction', price=60, shipping=0, currency='USD', format='auction'),
        ])
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    response = client.post('/api/collectables/queue/scan', json={
        'q': 'sebastian walcott 1st bowman auto /499', 'expected_value': 100, 'max_price': 90,
    })
    assert response.status_code == 200
    rows = {r['item_id']: r for r in response.json()['rows']}
    assert len(rows) == 5
    assert rows['deal']['deal'] and rows['deal']['discount_pct'] == 20
    assert rows['auction']['auction_candidate']
    for key in ('shipping-over-budget', 'unknown-shipping', 'foreign'):
        assert not rows[key]['deal']


def test_queue_optional_targets_and_validation(monkeypatch):
    monkeypatch.setattr(collectables.Ebay, 'search', lambda *a, **kw: pd.DataFrame([dict(item_id='real', price=185, shipping=4.5, currency='USD', format='fixed')]))
    payload = {'q': 'Ohtani', 'condition': 'PSA 10'}
    row = client.post('/api/collectables/queue/scan', json=payload).json()['rows'][0]
    assert not row['deal']
    assert row['delivered_price'] == 189.5
    assert client.post('/api/collectables/queue/scan', json={**payload, 'max_price': 190}).json()['rows'][0]['deal']
    assert client.post('/api/collectables/queue/scan', json={**payload, 'expected_value': 250}).json()['rows'][0]['deal']
    for invalid in ({'q': '  '}, {'expected_value': 0}, {'max_price': -1}, {'min_discount': 101}, {'expected_value': 'Infinity'}):
        assert client.post('/api/collectables/queue/scan', json={**payload, **invalid}).status_code == 422


def test_queue_scan_failure_is_explicit(monkeypatch):
    for error, status in ((EbayAccessError('secret'), 503), (EbayError('secret'), 502)):
        def fail(*a, **kw):
            raise error
        monkeypatch.setattr(collectables.Ebay, 'search', fail)
        response = client.post('/api/collectables/queue/scan', json={'q': 'Walcott'})
        assert response.status_code == status
        assert 'secret' not in response.text


def test_queue_condition_filters(monkeypatch):
    calls = []
    def search(self, query, **kwargs):
        calls.append(kwargs)
        return pd.DataFrame()
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    for payload in ({'q': 'Walcott PSA 9'}, {'q': 'Walcott', 'condition': 'PSA 8'}, {'q': 'Walcott ungraded'}):
        assert client.post('/api/collectables/queue/scan', json=payload).status_code == 200
    assert (calls[0]['grader'], calls[0]['grade']) == ('PSA', 9)
    assert calls[1]['grade'] == 8
    assert calls[2]['graded'] is False
    assert client.post('/api/collectables/queue/scan', json={'q': 'Walcott', 'condition': 'PSA 11'}).status_code == 422


def test_queue_sold_estimate_excludes_other_grades_lots_and_currency(monkeypatch):
    def sold(self, query, **kwargs):
        assert kwargs['grade'] == 10 and kwargs['grader'] == 'PSA'
        return pd.DataFrame([
            dict(item_id=str(i), title=title, sold_price=price, currency=currency)
            for i, (title, price, currency) in enumerate([
                ('Walcott PSA 10', 100, 'USD'), ('Walcott PSA 10', 150, 'USD'),
                ('Walcott PSA 10', 200, 'USD'), ('Walcott PSA 9', 1, 'USD'),
                ('Walcott PSA 10 lot', 1, 'USD'), ('Walcott PSA 10', 1, 'EUR')])])
    monkeypatch.setattr(collectables.Ebay, 'sold', sold)
    monkeypatch.setattr(collectables.Ebay, 'search', lambda *a, **kw: (_ for _ in ()).throw(AssertionError()))
    result = client.post('/api/collectables/queue/value', json={'q': 'Walcott PSA 10', 'expected_value': 999}).json()
    assert result['value'] == 150 and result['count'] == 3
    assert result['source'] == 'sold' and result['condition'] == 'PSA 10'
    assert result['estimated_at']


def test_queue_estimate_asking_fallback_and_insufficient_comps(monkeypatch):
    monkeypatch.setattr(collectables.Ebay, 'sold', lambda *a, **kw: (_ for _ in ()).throw(EbayAccessError('private')))
    rows = [dict(item_id=str(i), title='Walcott ungraded', price=p, shipping=5, currency='USD', format='fixed')
            for i, p in enumerate([20, 30, 1000])]
    rows += [dict(item_id='missing-shipping', title='Walcott', price=1, shipping=None, currency='USD', format='fixed')]
    def search(self, query, **kwargs):
        assert kwargs['graded'] is False and kwargs['buying'] == 'fixed'
        return pd.DataFrame(rows)
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    result = client.post('/api/collectables/queue/value', json={'q': 'Walcott'}).json()
    assert result['value'] == 35 and result['count'] == 3 and result['source'] == 'asking'
    rows.pop(0)
    result = client.post('/api/collectables/queue/value', json={'q': 'Walcott'}).json()
    assert result['value'] is None and result['status'] == 'unavailable'
    assert 'private' not in str(result)


def test_queue_rejects_psa_half_grades():
    for endpoint in ('scan', 'value'):
        for payload in ({'q': 'Walcott', 'condition': 'PSA 8.5'}, {'q': 'Walcott PSA 8.5'}):
            assert client.post(f'/api/collectables/queue/{endpoint}', json=payload).status_code == 422


def test_top250_wording_and_year_only(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from api import deps
    board = pd.DataFrame([
        dict(prospect_id='a', Name='José Smith', Team='SEA', Pos='SS', FV='45+', Hit='30 / 55', Game='25 / 50', overall_rank=1, scouting_report='First paragraph.\n\nSecond paragraph.', source_path='/players/jose-smith/123/stats'),
        dict(prospect_id='b', Name='Joe Pitcher', Team='BOS', Pos='RHP', FB='50 / 60', CMD='40 / 50', overall_rank=100),
        dict(prospect_id='c', Name='Other Player', Team='NYY', Pos='CF', overall_rank=101),
        dict(prospect_id='d', Name='Boundary Player', Team='NYY', Pos='CF', overall_rank=250),
        dict(prospect_id='e', Name='Outside Player', Team='NYY', Pos='CF', overall_rank=251),
    ])
    from bball.storage import DataStore
    store = DataStore(tmp_path)
    monkeypatch.setattr(deps, 'get_data', lambda: SimpleNamespace(prospects=lambda season: board, store=store))
    reference = {'year': 2024, 'sources': ['https://example.com/checklist']}
    monkeypatch.setattr(collectables.prospect_review, 'year_reference', lambda *a: reference)
    response = client.get('/api/collectables/prospect-cards').json()
    assert [r['prospect_id'] for r in response['rows']] == ['a', 'b', 'c', 'd']
    assert all(r['first_bowman_year'] == 2024 for r in response['rows'])
    assert response['rows'][0]['FV'] == '45+'
    assert response['rows'][1]['FV'] is None
    assert response['rows'][0]['Hit'] == '30 / 55'
    assert response['rows'][0]['Game'] == '25 / 50'
    assert response['rows'][1]['FB'] == '50 / 60'
    assert response['rows'][1]['CMD'] == '40 / 50'
    assert response['rows'][1]['Hit'] is None
    assert response['rows'][0]['scouting_report'] == 'First paragraph.\n\nSecond paragraph.'
    assert response['rows'][0]['source_path'] == '/players/jose-smith/123/stats'
    assert response['rows'][1]['scouting_report'] is None
    auctions = client.get('/api/collectables/prospect-auctions').json()
    assert auctions['rows'][0]['FV'] == '45+'
    assert auctions['rows'][0]['Hit'] == '30 / 55'
    assert auctions['rows'][0]['overall_rank'] == 1
    assert auctions['rows'][0]['scouting_report'] == response['rows'][0]['scouting_report']

    def search(self, query, **kwargs):
        assert 'jose smith' in query and 'auto' in query and 'refractor' in query
        assert kwargs['limit'] == 10000
        return pd.DataFrame([
            dict(item_id='yes', title='2024 Jose Smith 1st Bowman Chrome Refractor Auto /499', price=100, currency='USD', format='fixed'),
            dict(item_id='yes', title='2024 Jose Smith 1st Bowman Chrome Refractor Auto /499', price=100, currency='USD', format='fixed'),
            dict(item_id='ip', title='2024 Jose Smith 1st Bowman Refractor IP Auto PSA BDC-22'),
            dict(item_id='redemption', title='2024 Jose Smith Bowman 1st Refractor Auto Redemption'),
            dict(item_id='no-auto', title='2024 Jose Smith 1st Bowman Refractor /499', price=1, currency='USD', format='fixed'),
            dict(item_id='non-auto', title='2024 Jose Smith 1st Bowman Refractor Non-Auto /499', price=2, currency='USD', format='fixed'),
            dict(item_id='wrong-year', title='2025 Jose Smith 1st Bowman Refractor Auto'),
            dict(item_id='unrelated', title='2024 Jose Smith Bowman Refractor Auto 1st round pick'),
            dict(item_id='lookup', title='Jose Smith 1st Bowman Refractor Auto'),
            dict(item_id='unknown', title='Jose Smith Bowman Chrome 1st Refractor Auto'),
        ])
    calls = []
    def item(self, item_id):
        calls.append(item_id)
        if item_id == 'unknown':
            raise EbayError('private detail')
        return {'specifics': {'Season': '2024', 'Autographed': 'No', 'Card Number': 'BDC-22'}}
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    monkeypatch.setattr(collectables.Ebay, 'item', item)
    response = client.get('/api/collectables/prospect-cards/a')
    assert response.status_code == 200
    data = response.json()
    assert [r['item_id'] for r in data['rows']] == ['yes', 'ip', 'redemption', 'unrelated', 'lookup', 'unknown']
    assert calls == ['lookup', 'unknown']  # No per-card details call when title has year.
    assert data['expected_year'] == 2024
    assert data['median_499']['raw']['median'] == 100
    assert data['median_499']['count'] == 1
    assert data['rows'][0]['is_499']
    assert collectables.prospect_prices.read_all(store, 2026)['a'] == data['median_499']
    assert data['review_summary']['passed'] == 6
    assert data['review_summary']['rejected'] == 3
    assert data['review_summary']['unverified'] == 1
    assert data['review_summary']['unavailable'] == 1
    assert 'private detail' not in response.text
    assert client.get('/api/collectables/prospect-cards/e').status_code == 404
    assert client.get('/api/collectables/prospect-cards?season=1900').status_code == 422
    def fail(*a, **kw):
        raise EbayAccessError('private credentials')
    monkeypatch.setattr(collectables.Ebay, 'search', fail)
    response = client.get('/api/collectables/prospect-cards/b')
    assert response.status_code == 503
    assert 'private credentials' not in response.text
    # Ranks 101 and 250 reach the search provider; rank 251 is rejected above.
    assert client.get('/api/collectables/prospect-cards/c').status_code == 503
    assert client.get('/api/collectables/prospect-cards/d').status_code == 503
    assert collectables.prospect_prices.read_all(store, 2026)['a'] == data['median_499']


def test_price_history_survives_player_leaving_board(data, monkeypatch):
    from api import deps
    from bball.collectables import prospect_prices
    snapshot = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    prospect_prices.save(data.store, 'former-prospect', 2026, snapshot)
    monkeypatch.setattr(deps, 'get_data', lambda: data)
    monkeypatch.setattr(data, 'prospects', lambda *a, **k: (_ for _ in ()).throw(AssertionError('No board fetch needed')))
    response = client.get('/api/collectables/prospect-cards/former-prospect/history')
    assert response.status_code == 200
    assert response.json()['rows'] == [{**snapshot, 'season': 2026}]
    assert client.get('/api/collectables/prospect-cards/missing/history').json()['rows'] == []


def test_price_history_excludes_legacy_unfiltered_observations(data, monkeypatch):
    from api import deps
    from bball.collectables import prospect_prices
    legacy = prospect_prices.summarize([], '2026-11-08T10:00:00+00:00')
    legacy.pop('selection_version')
    current = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    prospect_prices.save(data.store, 'a', 2026, legacy)
    prospect_prices.save(data.store, 'a', 2026, current)
    monkeypatch.setattr(deps, 'get_data', lambda: data)
    response = client.get('/api/collectables/prospect-cards/a/history')
    assert response.status_code == 200
    assert response.json()['rows'] == [{**current, 'season': 2026}]
    assert response.json()['legacy_observations'] == 1


def test_top_prospects_includes_each_team_top25_without_overall_rank(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from api import deps
    from bball.storage import DataStore
    rows = [
        dict(prospect_id='overall', Name='Overall Only', Team='SEA', overall_rank=250, org_rank=30),
        dict(prospect_id='both', Name='Both Lists', Team='SEA', overall_rank=2, org_rank=1),
        dict(prospect_id='both', Name='Both Lists', Team='SEA', overall_rank=2, org_rank=1),
        dict(prospect_id='unranked', Name='Team Only', Team='SEA', overall_rank=None, org_rank=25),
        dict(prospect_id='beyond', Name='Beyond Overall', Team='BOS', overall_rank=251, org_rank=25),
        dict(prospect_id='missing', Name='Other Team', Team='NYY', overall_rank=0, org_rank=1),
        dict(prospect_id='outside', Name='Outside', Team='BOS', overall_rank=251, org_rank=26),
        dict(prospect_id='no-ranks', Name='No Ranks', Team='SEA', overall_rank=None, org_rank=None),
        dict(prospect_id='no-team', Name='No Team', Team=None, overall_rank=None, org_rank=1),
    ]
    store = DataStore(tmp_path)
    monkeypatch.setattr(deps, 'get_data', lambda: SimpleNamespace(prospects=lambda season: pd.DataFrame(rows), store=store))
    monkeypatch.setattr(collectables.prospect_review, 'year_reference', lambda *a: None)
    response = client.get('/api/collectables/prospect-cards')
    assert response.status_code == 200
    players = response.json()['rows']
    assert [p['prospect_id'] for p in players] == ['both', 'overall', 'beyond', 'missing', 'unranked']
    assert players[-1]['overall_rank'] is None and players[-1]['org_rank'] == 25
    assert players[-2]['overall_rank'] is None
    # The individual scan uses the same expanded eligibility, without hitting eBay.
    def fail(*a, **kw):
        raise EbayAccessError('Not configured')
    monkeypatch.setattr(collectables.Ebay, 'search', fail)
    assert client.get('/api/collectables/prospect-cards/unranked').status_code == 503
    assert client.get('/api/collectables/prospect-cards/outside').status_code == 404
