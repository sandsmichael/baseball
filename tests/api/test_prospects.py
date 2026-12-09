import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import prospects
from bball.retrievers.prospects import parse_board


def page(rows, year=2026, group='prospect'):
    data = {'props': {'pageProps': {'dehydratedState': {'queries': [
        {'queryKey': ['prospects/the-board', {'draft': f'{year}{group}'}], 'state': {'data': rows}}
    ]}}}}
    return '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(data) + '</script>'


def test_board_preserves_plus_grades_and_minor_ids():
    df = parse_board(page([{'minorMasterId': 'sa123', 'playerName': 'Test', 'cFV': '45+',
                           'cOVR': '', 'cORG': '2', 'Summary': 'Publisher prose'}]), 2026)
    assert df.iloc[0]['prospect_id'] == 'sa123'
    assert df.iloc[0]['FV'] == '45+'
    assert pd.isna(df.iloc[0]['overall_rank'])
    assert 'Summary' not in df
    with pytest.raises(ValueError, match='not published'):
        parse_board(page([], 2025), 2026)


@pytest.fixture
def client(data, monkeypatch):
    rows = [{'minorMasterId': 'sa123', 'playerName': 'Same Name', 'Team': 'PIT',
             'cFV': '45+', 'cOVR': '10', 'cORG': '2', 'UPURL': '/players/test/123/stats/batting',
             'cETA': '2027', 'Age': '20.5', 'cRisk': 'High', 'Hit': '40 / 55',
             'Summary': 'Original scouting prose.\nSecond paragraph with development details.'},
            {'minorMasterId': 'sa456', 'playerName': 'Same Name', 'Team': 'BOS', 'cOVR': ''}]
    frame = parse_board(page(rows), 2026)
    frame['graduated'] = False
    data.store.save('fangraphs', 'prospects', 2026, frame)
    data.store.save('fangraphs', 'minor_league', '2026_bat', pd.DataFrame([
        {'prospect_id': 'sa123', 'PA': 200, 'AVG': .300, 'StatsLevel': 'AA,AAA'},
        {'prospect_id': 'unranked', 'PA': 700, 'AVG': .400, 'StatsLevel': 'AAA'},
    ]))
    data.store.save('fangraphs', 'minor_league', '2026_pit', pd.DataFrame())
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    with TestClient(app) as client:
        yield client


def test_stats_join_by_id_and_preserve_rates(client):
    response = client.get('/api/research/prospects?view=stats&season=2026')
    assert response.status_code == 200
    rows = response.json()['rows']
    assert len(rows) == 1
    assert rows[0]['prospect_id'] == 'sa123'
    assert rows[0]['AVG'] == .300
    assert rows[0]['PA'] == 200
    assert client.get('/api/research/prospects?view=stats&season=2026&kind=pit').json()['rows'] == []


@pytest.mark.parametrize('view', ['rankings', 'values', 'reports'])
def test_board_views_and_reports(client, view):
    response = client.get(f'/api/research/prospects?view={view}&season=2026')
    assert response.status_code == 200
    result = response.json()
    assert len(result['rows']) == 2
    assert result['rows'][0]['FV'] == '45+'
    assert '45+ future-value' in result['rows'][0]['report']
    assert result['rows'][1]['overall_rank'] is None
    assert result['updated_at']


def test_invalid_inputs(client):
    for query in ('view=bad', 'season=1900', 'kind=bad'):
        assert client.get('/api/research/prospects?' + query).status_code == 422


def test_reports_include_full_source_text_and_missing_report(client):
    result = client.get('/api/research/prospects?view=reports&season=2026').json()
    assert result['rows'][0]['scouting_report'] == (
        'Original scouting prose.\nSecond paragraph with development details.')
    assert result['rows'][1]['scouting_report'] is None
    keys = {column['key'] for column in result['columns']}
    assert 'scouting_report' in keys
    assert 'report' not in keys


def test_player_profile_and_missing_player(client):
    result = client.get('/api/research/prospects/players/sa123?season=2026')
    assert result.status_code == 200
    profile = result.json()
    assert profile['stats']['bat']['rows'][0]['PA'] == 200
    assert profile['stats']['pit']['rows'] == []
    assert profile['tools'][0]['grades'] == '40 / 55'
    assert client.get('/api/research/prospects/players/missing?season=2026').status_code == 404


def test_pitcher_filter_empty_and_hitter_columns(client):
    assert client.get('/api/research/prospects?view=values&season=2026&kind=pit').json()['rows'] == []
    data = client.get('/api/research/prospects?view=values&season=2026&kind=bat').json()
    keys = {c['key'] for c in data['columns']}
    assert 'Hit_current' in keys
    assert 'Hit_future' in keys
    assert 'FB_current' not in keys


def test_watchlist_snapshot_persists_without_source(client, data, monkeypatch):
    from bball.research import watchlist
    from bball.storage import DataStore
    url = '/api/research/prospects/watchlist/sa123'
    assert client.get('/api/research/prospects/watchlist').json() == {'rows': []}
    response = client.put(url, params={'season': 2026})
    assert response.status_code == 200
    assert response.json()['rows'][0]['Name'] == 'Same Name'
    snapshot = client.get(url).json()
    assert snapshot['stats']['bat']['rows'][0]['PA'] == 200
    # A new store instance sees the persisted record; no source fetch is needed to read it.
    fresh = DataStore(data.store.root)
    assert watchlist.read(fresh, 'sa123') == snapshot
    monkeypatch.setattr(data, 'prospects', lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('offline')))
    assert client.get(url).json() == snapshot
    assert len(client.put(url, params={'season': 2026}).json()['rows']) == 1
    assert client.delete(url).json() == {'rows': []}
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 200


def test_watchlist_rejects_missing_prospect(client):
    assert client.put('/api/research/prospects/watchlist/missing?season=2026').status_code == 404
    assert client.get('/api/research/prospects/watchlist').json()['rows'] == []


def test_watchlist_concurrent_writes(data):
    from concurrent.futures import ThreadPoolExecutor
    from bball.research import watchlist
    def save(i):
        watchlist.save(data.store, str(i), {'season': 2026, 'player': {'Name': str(i)}})
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(save, range(12)))
    assert len(watchlist.entries(data.store)) == 12


@pytest.mark.parametrize('graduate_rows', [[], [{'minorMasterId': 'grad', 'playerName': 'Same Name'}]])
def test_graduate_board_filters_by_id_and_refreshes_old_cache(data, monkeypatch, graduate_rows):
    from types import SimpleNamespace
    from bball.retrievers import prospects as source

    rows = [
        {'minorMasterId': 'grad', 'playerName': 'Same Name', 'mlevel': 'AAA', 'cOVR': '1'},
        {'minorMasterId': 'rookie', 'playerName': 'Same Name', 'mlevel': 'MLB', 'cOVR': '2'},
    ]
    # Existing caches have no graduation metadata and must be fetched again.
    data.store.save('fangraphs', 'prospects', 2026, parse_board(page(rows), 2026))
    calls = []

    def get(url):
        calls.append(url)
        return SimpleNamespace(text=page(graduate_rows, group='graduates')
                               if url.endswith('-graduates') else page(rows))

    monkeypatch.setattr(source.http, 'get', get)
    result = data.prospects(2026)
    expected = ['rookie'] if graduate_rows else ['grad', 'rookie']
    assert result['prospect_id'].tolist() == expected
    assert result.iloc[-1]['Level'] == 'MLB'
    assert result.iloc[-1]['overall_rank'] == 2
    assert len(calls) == 2
    assert data.prospects(2026)['prospect_id'].tolist() == expected
    assert len(calls) == 2


@pytest.mark.parametrize('view', ['rankings', 'stats', 'values', 'reports'])
def test_graduates_excluded_from_api(client, data, view):
    frame = data.prospects(2026)
    frame.loc[frame['prospect_id'] == 'sa123', 'graduated'] = True
    data.store.save('fangraphs', 'prospects', 2026, frame)
    result = client.get(f'/api/research/prospects?view={view}&season=2026')
    assert result.status_code == 200
    assert all(row['prospect_id'] != 'sa123' for row in result.json()['rows'])


def test_rankings_show_stored_499_median_by_player_id(client, data):
    from bball.collectables import prospect_prices
    snapshot = prospect_prices.summarize([
        {'item_id': 'one', 'title': '1st Bowman Auto Refractor /499', 'price': 100, 'currency': 'USD'},
        {'item_id': 'two', 'title': '1st Bowman Auto Refractor /499', 'price': 200, 'currency': 'USD'},
        {'item_id': 'three', 'title': '1st Bowman Auto Refractor /499 PSA 10', 'price': 800, 'currency': 'USD'},
        {'item_id': 'four', 'title': '1st Bowman Auto Refractor /499 PSA 9', 'price': 300, 'currency': 'USD'},
        {'item_id': 'five', 'title': '1st Bowman Auto Refractor /499 PSA8', 'price': 900, 'currency': 'USD'},
    ], '2026-11-09T10:00:00+00:00')
    prospect_prices.save(data.store, 'sa123', 2026, snapshot)
    result = client.get('/api/research/prospects?view=rankings&season=2026').json()
    first, second = result['rows']
    assert first['bowman_499_raw_median'] == 150
    assert first['bowman_499_raw_count'] == 2
    assert first['bowman_499_psa9_median'] == 300
    assert first['bowman_499_psa9_count'] == 1
    assert first['bowman_499_psa10_median'] == 800
    assert first['bowman_499_psa10_count'] == 1
    assert first['bowman_499_as_of'] == snapshot['as_of']
    assert second['bowman_499_raw_median'] is None  # Same name, different player ID.
    assert second['bowman_499_as_of'] is None
    assert {'bowman_499_raw_median', 'bowman_499_raw_count', 'bowman_499_as_of'} <= {c['key'] for c in result['columns']}


def test_rankings_age_next_to_eta(client):
    result = client.get('/api/research/prospects?view=rankings&season=2026').json()
    keys = [column['key'] for column in result['columns']]
    assert keys[keys.index('ETA') + 1] == 'Age'
    rows = {row['prospect_id']: row for row in result['rows']}
    assert rows['sa123']['Age'] == 20.5
    assert rows['sa456']['Age'] is None


def test_named_watchlists_preserve_independent_memberships(client):
    base = '/api/research/prospects'
    assert client.get(f'{base}/watchlists').json()['rows'] == [
        {'id': 'prospects', 'name': 'Prospect Watchlist', 'kind': 'prospects'},
        {'id': 'cards', 'name': 'Card Watchlist', 'kind': 'cards'},
    ]
    created = client.post(f'{base}/watchlists', json={'name': 'Next season', 'kind': 'prospects'})
    assert created.status_code == 201
    list_id = created.json()['id']
    url = f'{base}/watchlist/sa123'
    assert client.put(url, params={'season': 2026, 'list_id': list_id}).status_code == 200
    assert client.get(f'{base}/watchlist').json()['rows'] == []
    assert client.get(url).status_code == 404
    assert client.get(url, params={'list_id': list_id}).status_code == 200
    assert client.put(url, params={'season': 2026}).status_code == 200
    assert client.delete(url, params={'list_id': list_id}).json()['rows'] == []
    assert len(client.get(f'{base}/watchlist').json()['rows']) == 1
    assert client.get(url, params={'list_id': list_id}).status_code == 404
    assert client.post(f'{base}/watchlists', json={'name': ' next season '}).status_code == 422
    assert client.post(f'{base}/watchlists', json={'name': '   '}).status_code == 422
    assert client.post(f'{base}/watchlists', json={'name': 'A', 'kind': 'bad'}).status_code == 422
    assert client.get(f'{base}/watchlist?list_id=missing').status_code == 404
    assert client.put(url, params={'season': 2026, 'list_id': 'cards'}).status_code == 200
    assert len(client.get(f'{base}/watchlist?list_id=cards').json()['rows']) == 1
    assert client.delete(url).json()['rows'] == []
    assert client.get(url, params={'list_id': 'cards'}).status_code == 200


def test_legacy_watchlist_migration_runs_once(data):
    import sqlite3
    from bball.research import watchlist
    path = data.store.path('research', 'prospect_watchlist', 'watchlist').with_suffix('.sqlite3')
    path.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {'season': 2026, 'player': {'Name': 'Legacy player'}}
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE prospects (id TEXT PRIMARY KEY, saved_at TEXT NOT NULL, snapshot TEXT NOT NULL)')
        db.execute('INSERT INTO prospects VALUES (?, ?, ?)', ('legacy', '2026-01-01', json.dumps(snapshot)))
    assert watchlist.read(data.store, 'legacy') == snapshot
    assert watchlist.entries(data.store)[0]['saved_at'] == '2026-01-01'
    assert watchlist.entries(data.store, 'cards') == []
    watchlist.remove(data.store, 'legacy')
    assert watchlist.entries(data.store) == []  # Opening the DB never reimports removed entries.
