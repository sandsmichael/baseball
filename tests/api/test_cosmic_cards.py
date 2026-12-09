import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import cosmic, research
from bball.collectables import cosmic_prices, prospect_prices
from bball.collectables.ebay import EbayAccessError, EbayError


@pytest.fixture
def cosmic_client(data, monkeypatch):
    board = pd.DataFrame([dict(IDfg=i, Name=f'Player {i}', Team='SEA', PA=600, G=162, WAR=i / 10)
                          for i in range(1, 106)] + [
                              dict(IDfg=999, Name='Unqualified Star', Team='SEA', PA=100, G=100, WAR=20),
                              dict(IDfg=1000, Name='No WAR', Team='SEA', PA=600, G=162, WAR=None)])
    monkeypatch.setattr(cosmic, 'get_data', lambda: data)
    monkeypatch.setattr(research, 'get_data', lambda: data)
    pitchers = pd.DataFrame([dict(IDfg=i, Name=f'Pitcher {i}', Team='SEA', IP=180, WAR=(i - 2000) / 10)
                             for i in range(2001, 2031)] + [
        dict(IDfg=105, Name='Player 105', Team='SEA', IP=180, WAR=10),
        dict(IDfg=9999, Name='Unqualified Pitcher', Team='SEA', IP=20, WAR=15),
    ])
    monkeypatch.setattr(data, 'season_snapshot', lambda kind, season: (board if kind == 'batting' else pitchers, False))
    with TestClient(app) as client:
        yield client


def test_top_100_batters_and_top_25_pitchers_by_war_deduplicated(cosmic_client):
    response = cosmic_client.get('/api/collectables/cosmic-cards?season=2026')
    assert response.status_code == 200
    result = response.json()
    assert result['min_pa'] == 502
    assert len(result['rows']) == 124
    assert result['min_ip'] == 162
    assert result['rows'][0]['batting_rank'] == 1
    assert result['rows'][0]['pitching_rank'] == 1
    assert sum('pitching_rank' in row for row in result['rows']) == 25
    assert result['rows'][100]['leaderboard_kind'] == 'pitching'
    assert result['rows'][100]['Pos'] == 'P'
    assert result['rows'][100]['pitching_rank'] == 2
    assert [row['prospect_id'] for row in result['rows']] == [str(i) for i in range(105, 5, -1)] + [str(i) for i in range(2030, 2006, -1)]
    assert result['rows'][0]['overall_rank'] == 1
    assert result['rows'][99]['overall_rank'] == 100
    assert result['rows'][-1]['overall_rank'] == 25
    assert cosmic_client.get('/api/collectables/cosmic-cards/2006?season=2026').status_code == 404
    assert cosmic_client.get('/api/collectables/cosmic-cards/9999?season=2026').status_code == 404
    assert cosmic_client.get('/api/collectables/cosmic-cards/5?season=2026').status_code == 404
    assert cosmic_client.get('/api/collectables/cosmic-cards?season=1800').status_code == 422


def test_serial_scan_and_history_without_grade_buckets(cosmic_client, data, monkeypatch):
    def listing(id, serial, price, grade='', **extra):
        return dict(item_id=id, title=f'2023 Player 105 Topps Cosmic Chrome RC Refractor /{serial} {grade}',
                    price=price, currency='USD', format='fixed', **extra)
    rows = [listing('raw', 99, 100), listing('psa9', 99, 200, 'PSA 9'), listing('psa10', 99, 600, 'PSA 10'),
            listing('raw', 99, 100), listing('299', 299, 30), listing('75', 75, 80), listing('50', 50, 150),
            listing('25', 25, 300), listing('eur', 99, 9000) | {'currency': 'EUR'},
            listing('zero', 99, 0), listing('other', 99, 999) | {'title': 'Other Player Cosmic Chrome RC Refractor /99'},
            listing('base', 99, 999) | {'title': 'Player 105 Cosmic Chrome RC Refractor'},
            listing('lot', 99, 999, 'Lot'), listing('wrong-set', 99, 999) | {'title': 'Player 105 Bowman RC Refractor /99'}]
    def search(self, query, **kwargs):
        assert 'player 105' in query and 'Cosmic Chrome' in query and '(rookie,RC)' in query
        assert 'Bowman' not in query and '/499' not in query
        return pd.DataFrame(rows)
    monkeypatch.setattr(cosmic.Ebay, 'search', search)
    response = cosmic_client.get('/api/collectables/cosmic-cards/105?season=2026')
    assert response.status_code == 200
    result = response.json()
    pricing = result['pricing']
    assert not {'raw', 'psa9', 'psa10'} & pricing.keys()
    assert pricing['serials']['99']['median'] == 200
    assert pricing['serials']['99']['count'] == 3
    assert pricing['serials']['299']['median'] == 30
    assert pricing['serials']['75']['median'] == 80
    assert pricing['serials']['50']['median'] == 150
    assert pricing['serials']['25']['median'] == 300
    assert all(row['serial'] and row['review']['year_verified'] is False for row in result['rows'])
    history = cosmic_client.get('/api/collectables/cosmic-cards/105/history').json()['rows']
    assert len(history) == 1 and history[0]['serials'] == pricing['serials']
    board = cosmic_client.get('/api/collectables/cosmic-cards?season=2026').json()
    assert board['rows'][0]['pricing'] == pricing
    assert prospect_prices.read_history(data.store, '105') == []
    assert prospect_prices.read_all(data.store, 2026, 'fv45-24') == {}
    monkeypatch.setattr(cosmic.Ebay, 'search', lambda *args, **kwargs: pd.DataFrame())
    empty = cosmic_client.get('/api/collectables/cosmic-cards/105?season=2026').json()['pricing']
    assert empty['serials']['99']['median'] is None
    assert empty['serials']['99']['count'] == 0
    assert len(cosmic_client.get('/api/collectables/cosmic-cards/105/history').json()['rows']) == 2


@pytest.mark.parametrize('error,status', [(EbayAccessError('no access'), 503), (EbayError('failed'), 502)])
def test_search_error_does_not_save_observation(cosmic_client, data, monkeypatch, error, status):
    def search(*args, **kwargs):
        raise error
    monkeypatch.setattr(cosmic.Ebay, 'search', search)
    assert cosmic_client.get('/api/collectables/cosmic-cards/105?season=2026').status_code == status
    assert prospect_prices.read_history(data.store, '105', cosmic_prices.QUERY_KEY) == []


@pytest.mark.parametrize('title,expected', [('/299', 299), ('12/99', 99), ('/ 75', 75), ('numbered to 50', 50),
    ('out of 25', 25), ('1/1', 1), ('/99 numbered to 99', 99), ('/99 /75', None), ('/0', None), ('2024/2025', None), ('Refractor', None)])
def test_serial_parser(title, expected):
    assert cosmic_prices.serial_number(title) == expected


@pytest.mark.parametrize('suffix,expected', [('RC Refractor /99', True), ('Rookie Refractor /50 PSA 10', True),
    ('RC /99', False), ('Refractor /99', False), ('Non-Rookie Refractor /99', False),
    ('Rookie Cup Refractor /99', False), ('RC Non-Refractor /99', False), ('RC Refractor /99 Lot', False)])
def test_cosmic_title_matching(suffix, expected):
    assert cosmic_prices.matches(f'2023 José Ramirez Cosmic Chrome {suffix}', 'Jose Ramirez') is expected


def test_top_pitcher_can_scan_and_save_serial_history(cosmic_client, monkeypatch):
    def search(self, query, **kwargs):
        assert 'pitcher 2030' in query
        return pd.DataFrame([dict(item_id='pitcher-99', title='2024 Pitcher 2030 Cosmic Chrome RC Refractor /99',
                                  price=75, currency='USD', format='fixed')])
    monkeypatch.setattr(cosmic.Ebay, 'search', search)
    response = cosmic_client.get('/api/collectables/cosmic-cards/2030?season=2026')
    assert response.status_code == 200
    assert response.json()['pricing']['serials']['99']['median'] == 75
    history = cosmic_client.get('/api/collectables/cosmic-cards/2030/history').json()['rows']
    assert len(history) == 1
    assert history[0]['serials']['99']['count'] == 1
