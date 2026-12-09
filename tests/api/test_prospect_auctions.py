from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import collectables
from bball.collectables import prospect_prices
from bball.collectables.ebay import EbayAccessError, EbayError


@pytest.fixture
def auction_client(data, monkeypatch):
    from api import deps
    board = pd.DataFrame([
        dict(prospect_id='a', Name='Jane Doe', Team='SEA', Pos='SS', FV='40', overall_rank=500, org_rank=30),
        dict(prospect_id='b', Name='Pitcher Name', Team='BOS', Pos='RHP', FV='40+', overall_rank=None, org_rank=20),
        dict(prospect_id='c', Name='High FV', Team='NYM', Pos='C', FV=60, overall_rank=1, org_rank=1),
        dict(prospect_id='low', Name='Low FV', Team='LAD', Pos='OF', FV='35+', overall_rank=2, org_rank=1),
        dict(prospect_id='unknown', Name='Unknown FV', Team='CHC', Pos='OF', FV=None, overall_rank=3, org_rank=1),
    ])
    monkeypatch.setattr(deps, 'get_data', lambda: data)
    monkeypatch.setattr(data, 'prospects', lambda season: board)
    monkeypatch.setattr(collectables.prospect_review, 'year_reference', lambda *args: {'year': 2024, 'sources': []})
    with TestClient(app) as client:
        yield client


def test_fv_40_includes_unranked_and_pitchers(auction_client):
    response = auction_client.get('/api/collectables/prospect-auctions?season=2026')
    assert response.status_code == 200
    assert {row['prospect_id'] for row in response.json()['rows']} == {'a', 'b', 'c'}
    assert auction_client.get('/api/collectables/prospect-auctions?season=1900').status_code == 422
    assert auction_client.get('/api/collectables/prospect-auctions/low?season=2026').status_code == 404


def test_auction_scan_filters_time_titles_and_year_without_saving_medians(auction_client, data, monkeypatch):
    now = datetime(2026, 11, 9, 12, tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now
    monkeypatch.setattr(collectables, 'datetime', Clock)
    def row(id, hours, **extra):
        return dict(item_id=id, title='2024 Jane Doe AUTO Chrome 1ST BOWMAN Refractor /99', format='auction',
                    end_time=(now + timedelta(hours=hours)).isoformat(), price=100, currency='USD', **extra)
    rows = [row('later', 2), row('soon', .5), row('soon', .5), row('six', 6), row('late', 7),
            row('expired', -1), row('exact-now', 0)]
    rows += [{**row('fixed', 1), 'format': 'fixed'}, {**row('bad-time', 1), 'end_time': 'invalid'},
             {**row('missing-time', 1), 'end_time': None},
             {**row('wrong-year', 1), 'title': '2025 Jane Doe 1st Bowman Auto Refractor /99'},
             {**row('non-auto', 1), 'title': '2024 Jane Doe 1st Bowman Non-Auto'},
             {**row('wrong-player', 1), 'title': '2024 Other Person 1st Bowman Auto Refractor /99'},
             {**row('no-first', 1), 'title': '2024 Jane Doe Bowman Auto'},
             {**row('in-person', 1), 'title': '2024 Jane Doe 1st Bowman Auto In Person'}]
    def search(self, query, **kwargs):
        assert 'jane doe' in query
        assert '(1st,first)' in query and 'autograph' in query
        assert 'refractor' in query and '/499' not in query
        assert kwargs == dict(aspects={'Sport': 'Baseball'}, limit=10000, buying='auction', ending_within_hours=6, sort='ending')
        return pd.DataFrame(rows)
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    response = auction_client.get('/api/collectables/prospect-auctions/a?season=2026&hours=6')
    assert response.status_code == 200
    result = response.json()
    assert [row['item_id'] for row in result['rows']] == ['soon', 'later']
    assert result['player']['FV'] == '40'
    assert result['median_499'] is None
    assert prospect_prices.read_all(data.store, 2026, 'fv45-6') == {}
    assert prospect_prices.read_history(data.store, 'a', 'fv45-6') == []
    assert prospect_prices.read_all(data.store, 2026) == {}
    assert prospect_prices.read_history(data.store, 'a') == []


@pytest.mark.parametrize('error,status', [(EbayAccessError('unavailable'), 503), (EbayError('bad response'), 502)])
def test_auction_provider_errors(auction_client, monkeypatch, error, status):
    def search(*args, **kwargs):
        raise error
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    assert auction_client.get('/api/collectables/prospect-auctions/a?season=2026').status_code == status


@pytest.mark.parametrize('hours', [6, 12, 24, 48, 120, None])
def test_auction_windows_and_default(auction_client, monkeypatch, hours):
    window = hours or 24
    now = datetime(2026, 11, 9, 12, tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now
    monkeypatch.setattr(collectables, 'datetime', Clock)
    def search(self, query, **kwargs):
        assert kwargs['ending_within_hours'] == window
        return pd.DataFrame([
            dict(item_id=id, title='2024 Jane Doe 1st Bowman Auto Refractor /99', format='auction',
                 end_time=(now + timedelta(hours=remaining)).isoformat())
            for id, remaining in [('inside', window - .01), ('boundary', window), ('outside', window + 1), ('ended', 0)]
        ])
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    params = {'season': 2026}
    if hours is not None:
        params['hours'] = hours
    response = auction_client.get('/api/collectables/prospect-auctions/a', params=params)
    assert response.status_code == 200
    assert [row['item_id'] for row in response.json()['rows']] == ['inside']


@pytest.mark.parametrize('hours', [2, 3, 72, -1, 'bad', '2.5'])
def test_auction_window_validation(auction_client, hours):
    assert auction_client.get('/api/collectables/prospect-auctions/a', params={'season': 2026, 'hours': hours}).status_code == 422


def test_auctions_do_not_save_or_surface_medians_and_preserve_top_prospect_history(auction_client, data, monkeypatch):
    now = datetime.now(UTC)
    rows = [dict(item_id=str(i), title=f'2024 Jane Doe 1st Bowman Auto Refractor /499 {grade}',
                 format='auction', end_time=(now + timedelta(hours=1)).isoformat(), price=price, currency='USD')
            for i, (grade, price) in enumerate([('Raw', 100), ('PSA 9', 200), ('PSA 10', 500)])]
    monkeypatch.setattr(collectables.Ebay, 'search', lambda *args, **kwargs: pd.DataFrame(rows))
    original = prospect_prices.summarize([], '2026-01-01T00:00:00+00:00')
    prospect_prices.save(data.store, 'a', 2026, original)
    # Existing auction observations are retained on disk, but no longer exposed or updated.
    prospect_prices.save(data.store, 'a', 2026, original, 'fv45-6')
    monkeypatch.setattr(prospect_prices, 'save', lambda *args, **kwargs: pytest.fail('Auction scan attempted to save medians'))
    monkeypatch.setattr(prospect_prices, 'summarize', lambda *args, **kwargs: pytest.fail('Auction scan attempted to aggregate medians'))
    result = auction_client.get('/api/collectables/prospect-auctions/a?season=2026&hours=6').json()
    assert len(result['rows']) == 3
    assert result['median_499'] is None
    board = auction_client.get('/api/collectables/prospect-auctions?season=2026&hours=6').json()
    assert all('median_499' not in row for row in board['rows'])
    history_url = '/api/collectables/prospect-cards/a/history'
    history = auction_client.get(history_url, params={'query_id': 'fv45', 'hours': 6}).json()
    assert history['rows'] == [] and history['tracking_enabled'] is False
    assert prospect_prices.read_all(data.store, 2026, 'fv45-6')['a'] == original
    assert len(prospect_prices.read_history(data.store, 'a', 'fv45-6')) == 1
    assert auction_client.get(history_url, params={'query_id': 'fv45', 'hours': 24}).json()['rows'] == []
    assert auction_client.get(history_url).json()['rows'][0]['as_of'] == original['as_of']
    assert prospect_prices.read_all(data.store, 2026)['a'] == original
    for params in ({'hours': 3}, {'query_id': 'unknown'}):
        assert auction_client.get(history_url, params=params).status_code == 422
    assert auction_client.get('/api/collectables/prospect-auctions?hours=3').status_code == 422


def test_no_limit_includes_distant_active_auctions_without_saving_history(auction_client, data, monkeypatch):
    now = datetime.now(UTC)
    def search(self, query, **kwargs):
        assert kwargs['buying'] == 'auction'
        assert 'ending_within_hours' not in kwargs
        return pd.DataFrame([
            dict(item_id=id, title='2024 Jane Doe 1st Bowman Auto Refractor /499',
                 format=kind, price=100, currency='USD',
                 end_time=(now + timedelta(hours=hours)).isoformat())
            for id, hours, kind in [('soon', 1, 'auction'), ('week', 168, 'auction'),
                                    ('month', 720, 'auction'), ('expired', -1, 'auction'), ('fixed', 1, 'fixed')]
        ])
    monkeypatch.setattr(collectables.Ebay, 'search', search)
    response = auction_client.get('/api/collectables/prospect-auctions/a?season=2026&hours=0')
    assert response.status_code == 200
    result = response.json()
    assert [row['item_id'] for row in result['rows']] == ['soon', 'week', 'month']
    assert result['median_499'] is None
    board = auction_client.get('/api/collectables/prospect-auctions?season=2026&hours=0').json()
    assert all('median_499' not in row for row in board['rows'])
    history = auction_client.get('/api/collectables/prospect-cards/a/history?query_id=fv45&hours=0').json()
    assert history['rows'] == []
    assert prospect_prices.read_history(data.store, 'a', 'fv45-0') == []
    assert prospect_prices.read_history(data.store, 'a', 'fv45-24') == []


@pytest.mark.parametrize('variation,serial', [
    ('Refractor /499', 499), ('Refractor /299', 299), ('Refractor /99', 99), ('Refractor /250', 250),
    ('Refractor /75', None), ('Refractor /50', None), ('Refractor /25', None),
    ('Superfractor /1', None), ('Xfractor numbered to 250', 250), ('Refractor 7 out of 99', 99),
    ('Refractor', None), ('Gold /50', None), ('Refractor /0', None),
    ('Refractor /99 /50', None), ('Non-Refractor /499', None),
])
def test_auctions_require_refractor_and_selected_unambiguous_serial(auction_client, monkeypatch, variation, serial):
    row = dict(item_id='serial-test', title=f'2024 Jane Doe 1st Bowman Auto {variation}',
               format='auction', end_time=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
               price=100, currency='USD')
    monkeypatch.setattr(collectables.Ebay, 'search', lambda *args, **kwargs: pd.DataFrame([row]))
    monkeypatch.setattr(prospect_prices, 'save', lambda *args, **kwargs: pytest.fail('Auction scan attempted to save medians'))
    result = auction_client.get('/api/collectables/prospect-auctions/a?season=2026').json()
    assert result['median_499'] is None
    assert [item['serial'] for item in result['rows']] == ([] if serial is None else [serial])
