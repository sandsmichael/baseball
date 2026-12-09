"""API tests with FastAPI's TestClient against a synthetic store and a fake Yahoo session (no network)."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import deps, projections as projection_tables
from api.cache import cache
from api.main import app
from api.routers import data as data_router
from api.routers import fantasy as fantasy_router
from api.routers import research as research_router

_spec = importlib.util.spec_from_file_location('yahoo_fixtures', Path(__file__).parents[1] / 'fantasy' / 'test_yahoo.py')
yfx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(yfx)

BATTING_1927 = pd.DataFrame({
    'IDfg': [1011327, 1007, 9999], 'mlbam_id': [121578, 121579, None], 'Name': ['Babe Ruth', 'Lou Gehrig', 'Bench Guy'],
    'Team': ['NYY', 'NYY', 'BOS'], 'Season': 1927, 'Age': [32, 24, 30], 'G': [151, 155, 20], 'PA': [691, 717, 50],
    'HR': [60, 47, 0], 'AVG': [0.356, 0.373, 0.2], 'BB%': [0.198, 0.152, 0.05], 'WAR': [12.9, 12.4, -0.3],
})
REGISTER = pd.DataFrame({
    'mlbam_id': [121578, 660271], 'IDfg': [1011327, 19755], 'bbref_id': ['ruthba01', 'ohtansh01'],
    'retro_id': ['ruthb101', 'ohtas001'], 'name_first': ['Babe', 'Shohei'], 'name_last': ['Ruth', 'Ohtani'],
    'Name': ['Babe Ruth', 'Shohei Ohtani'], 'first_season': [1914, 2018], 'last_season': [1935, 2026],
})


@pytest.fixture
def client(data, monkeypatch, tmp_path):
    data.store.save('fangraphs', 'batting', 1927, BATTING_1927)
    data.store.save('chadwick', 'register', 'all', REGISTER)
    for module in (research_router, fantasy_router, data_router, projection_tables):
        monkeypatch.setattr(module, 'get_data', lambda: data)
    monkeypatch.setattr(deps, 'creds_file', lambda: tmp_path / 'missing' / 'yahoo_oauth.json')
    cache.clear()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def yahoo(client, monkeypatch, tmp_path):
    """Pretend credentials exist and route Yahoo calls to the synthetic payloads."""
    creds = tmp_path / 'yahoo_oauth.json'
    creds.write_text('{}')
    monkeypatch.setattr(deps, 'creds_file', lambda: creds)
    monkeypatch.setattr(deps, '_session', yfx.fake_session())
    monkeypatch.setattr(deps, '_clients', {})
    cache.set('leagues', yfx.LEAGUES)
    return client


def test_health(client):
    r = client.get('/api/health')
    assert r.status_code == 200
    assert r.json()['status'] == 'ok'
    assert r.json()['yahoo_configured'] is False


def test_leaderboard_qualified_and_columns(client):
    r = client.get('/api/research/leaderboards/batting', params={'season': 1927})
    assert r.status_code == 200
    body = r.json()
    assert body['min_pa'] == round(3.1 * 155)
    assert [row['Name'] for row in body['rows']] == ['Babe Ruth', 'Lou Gehrig']  # sorted by WAR, bench guy filtered
    cols = {c['key']: c for c in body['columns']}
    assert cols['HR']['format'] == 'int' and cols['AVG']['format'] == 'rate'
    assert body['rows'][0]['IDfg'] == 1011327  # ids ride along without being listed as columns
    assert 'IDfg' not in cols


def test_leaderboard_min_pa_and_group(client):
    body = client.get('/api/research/leaderboards/batting',
                      params={'season': 1927, 'min_pa': 0, 'group': 'advanced'}).json()
    assert len(body['rows']) == 3
    assert {c['key'] for c in body['columns']} == {'Name', 'Team', 'PA', 'BB%', 'AVG', 'WAR'}
    assert body['rows'][2]['mlbam_id'] is None  # NaN → null


def test_leaderboard_validation(client):
    assert client.get('/api/research/leaderboards/batting', params={'season': 1800}).status_code == 422
    r = client.get('/api/research/leaderboards/fielding')
    assert r.status_code == 422 and 'error' in r.json()


def test_leaderboard_serves_snapshot_and_exposes_refresh_state(client, data, monkeypatch):
    calls = []

    def snapshot(name, season):
        calls.append((name, season))
        return BATTING_1927.copy(), True

    monkeypatch.setattr(data, 'season_snapshot', snapshot)
    body = client.get('/api/research/leaderboards/batting', params={'season': 1927}).json()
    assert body['refreshing'] is True
    assert body['rows'][0]['Name'] == 'Babe Ruth'
    assert body['min_pa'] == round(3.1 * 155)
    assert calls == [('batting', 1927)]  # qualification reuses the same snapshot


def test_pitching_snapshot_includes_war_and_qualification_refresh(client, data, monkeypatch):
    calls = []

    def snapshot(name, season):
        calls.append((name, season))
        if name == 'batting':
            return BATTING_1927.copy(), True
        return pd.DataFrame({'Name': ['Pitcher'], 'IP': [200], 'WAR': [5]}), False

    monkeypatch.setattr(data, 'season_snapshot', snapshot)
    body = client.get('/api/research/leaderboards/pitching',
                      params={'season': 1927, 'group': 'advanced'}).json()
    assert body['refreshing'] is True and body['min_ip'] == 155
    assert body['rows'][0]['WAR'] == 5
    assert 'WAR' not in {col['key'] for col in body['columns']}
    assert calls == [('pitching', 1927), ('batting', 1927)]
    calls.clear()
    body = client.get('/api/research/leaderboards/pitching', params={'season': 1927, 'min_ip': 0}).json()
    assert body['refreshing'] is False and calls == [('pitching', 1927)]


def test_player_search(client):
    r = client.get('/api/research/players/search', params={'q': 'ohtani'})
    assert r.status_code == 200
    assert r.json()['players'] == [{'id': 19755, 'mlbam_id': 660271, 'name': 'Shohei Ohtani',
                                    'first_season': 2018, 'last_season': 2026, 'years': '2018-2026'}]


def test_systems(client):
    systems = client.get('/api/fantasy/draft/systems').json()['systems']
    assert {s['key'] for s in systems} >= {'steamer', 'atc'}


def test_data_status(client):
    body = client.get('/api/data/status').json()
    assert {(d['source'], d['dataset']) for d in body['datasets']} == {('fangraphs', 'batting'), ('chadwick', 'register')}
    assert body['total_files'] == 2


def test_dataset_rows(client):
    url = '/api/data/datasets/fangraphs/batting'
    body = client.get(url).json()
    assert body['key'] == '1927' and body['total'] == 3 and body['page_size'] == 25
    assert {'key': 'HR', 'dtype': 'int'} in body['columns'] and body['keys'][0]['rows'] == 3

    body = client.get(url, params={'filters': '{"Team": "nyy", "HR": ">50"}'}).json()
    assert [r['Name'] for r in body['rows']] == ['Babe Ruth'] and body['filtered'] == 1

    body = client.get(url, params={'sort': 'WAR', 'q': 'e', 'page_size': 1, 'page': 1}).json()
    assert body['filtered'] == 3 and [r['Name'] for r in body['rows']] == ['Lou Gehrig']

    body = client.get(url, params={'filters': '{"PA": "100..700", "Name": "!guy"}', 'sort': 'PA', 'desc': True}).json()
    assert [r['Name'] for r in body['rows']] == ['Babe Ruth']


@pytest.mark.parametrize('params, status', [
    ({'key': '1700'}, 404), ({'filters': '[1]'}, 422), ({'filters': '{"HR": "lots"}'}, 422),
    ({'filters': '{"nope": "1"}'}, 422), ({'sort': 'nope'}, 422),
])
def test_dataset_rows_errors(client, params, status):
    r = client.get('/api/data/datasets/fangraphs/batting', params=params)
    assert r.status_code == status and r.json()['error']
    assert client.get('/api/data/datasets/nope/batting').status_code == 404


@pytest.mark.parametrize('method, path', [
    ('get', '/api/fantasy/leagues'),
    ('get', '/api/fantasy/dashboard/il-candidates'),
    ('get', '/api/fantasy/leagues/123/roster'),
    ('post', '/api/fantasy/dashboard/auto-start-pitchers'),
])
def test_fantasy_503_without_credentials(client, method, path):
    r = getattr(client, method)(path)
    assert r.status_code == 503
    assert r.json()['error'] == deps.CREDS_MISSING


def test_fantasy_reads_with_fake_yahoo(yahoo):
    r = yahoo.get('/api/fantasy/dashboard/il-candidates')
    assert r.status_code == 200
    assert [c['name'] for c in r.json()['candidates']] == ['Mike Trout']
    assert r.json()['cached_age'] is not None

    rosters = yahoo.get('/api/fantasy/dashboard/rosters').json()['rosters']
    assert rosters['slots'][:2] == ['OF', 'Util'] and rosters['teams']['Mine']['OF'] == 'Aaron Judge'

    roster = yahoo.get('/api/fantasy/leagues/1/roster').json()['roster']
    assert {p['name'] for p in roster} >= {'Aaron Judge', 'Paul Skenes'}

    assert yahoo.get('/api/fantasy/leagues').json()['leagues'][0]['league_id'] == '1'


def test_fantasy_action_failure_is_clean(yahoo):
    r = yahoo.post('/api/fantasy/leagues/1/drop', json={'player': 'Nobody Here'})
    assert r.status_code == 500
    assert r.json() == {'success': False, 'message': "'Nobody Here' is not on your roster"}


@pytest.mark.parametrize('kind', ['bat', 'pit'])
def test_projection_leaderboard_all_stats_and_source_season(client, data, monkeypatch, kind):
    calls = []

    def projections(k, system):
        calls.append((k, system))
        return pd.DataFrame({
            'IDfg': [1, 2], 'Name': ['One', 'Two'], 'Team': ['NYY', 'BOS'],
            'Season': [2027, 2027], 'WAR': [1.0, 5.0], 'HR': [10.25, 25.75],
            'provider_metric': [0.5, 0.8], 'playerid': ['1', '2'], 'UPURL': ['/one', '/two'],
        })

    monkeypatch.setattr(data, 'projections', projections)
    response = client.get('/api/research/projections', params={'kind': kind, 'system': 'atc'})
    assert response.status_code == 200
    body = response.json()
    assert calls == [(kind, 'atc')]
    assert body['seasons'] == [2027]
    assert [r['IDfg'] for r in body['rows']] == [2, 1]
    assert body['rows'][0]['HR'] == 25.75
    cols = {c['key']: c for c in body['columns']}
    assert 'provider_metric' in cols and cols['HR']['format'] == 'dec1'
    assert not {'IDfg', 'playerid', 'UPURL'} & cols.keys()
    assert body['valuation'] is None
    assert not any(key.startswith(('h2h_', 'roto_', 'points_', 'percentile_', 'z_')) or key == 'projected_points' for key in cols)
    assert all('roto_value' not in row for row in body['rows'])


def test_projection_leaderboard_unknown_season_empty_and_validation(client, data, monkeypatch):
    monkeypatch.setattr(data, 'projections', lambda *args: pd.DataFrame({'Name': ['One'], 'PA': [20]}))
    assert client.get('/api/research/projections').json()['seasons'] == []
    monkeypatch.setattr(data, 'projections', lambda *args: pd.DataFrame())
    body = client.get('/api/research/projections').json()
    assert body['rows'] == [] and body['seasons'] == []
    assert client.get('/api/research/projections?system=invalid').status_code == 422
    assert client.get('/api/research/projections?kind=invalid').status_code == 422


def test_projection_percentile_values(client, data, monkeypatch):
    frame = pd.DataFrame({'Name': ['A', 'B', 'C'], 'PA': [600, 500, 400], 'AB': [500, 400, 300],
                          'R': [100, 80, 60], 'HR': [40, 30, 20], 'RBI': [100, 80, 60],
                          'SB': [20, 10, 5], 'AVG': [.3, .28, .25], '1B': [90, 80, 70],
                          '2B': [30, 20, 10], '3B': [3, 2, 1], 'BB': [70, 60, 50], 'HBP': [5, 4, 3]})
    monkeypatch.setattr(data, 'projections', lambda *args: frame)
    response = client.get('/api/fantasy/draft/leaderboard')
    assert response.status_code == 200
    body = response.json()
    for key in ('h2h_value', 'roto_value', 'points_value'):
        assert [r[key] for r in body['rows']] == [100, 50, 0]
    assert body['valuation']['category_players'] == 3
    cols = {c['key'] for c in body['columns']}
    assert {'h2h_value', 'roto_value', 'points_value', 'percentile_AVG_impact'} <= cols
    assert not {'auction_value', 'value_above_replacement', 'hitter_rank'} & cols
    params = client.get('/openapi.json').json()['paths']['/api/fantasy/draft/leaderboard']['get']['parameters']
    assert {p['name'] for p in params} == {'kind', 'system', 'season', 'scale'}


@pytest.mark.parametrize('system', ['steamer', 'atc'])
@pytest.mark.parametrize('ranking', ['WAR', 'PA'])
def test_projection_top_500_pool_before_all_percentiles(client, data, monkeypatch, system, ranking):
    from bball.fantasy.valuation import VALUE_COLUMNS, value_hitters

    frame = pd.DataFrame({
        'IDfg': range(2000), 'Name': [f'Player {i}' for i in range(2000)],
        'PA': range(1, 2001), 'AB': range(1, 2001),
        **{stat: range(2000) for stat in ['R', 'HR', 'RBI', 'SB', '1B', '2B', '3B', 'BB', 'HBP']},
        'AVG': [0.2 + i / 10000 for i in range(2000)],
    })
    if ranking == 'WAR':
        # Rank differently from playing time to verify which cutoff is used.
        frame['WAR'] = list(reversed(range(2000)))
    monkeypatch.setattr(data, 'projections', lambda *args: frame)
    body = client.get('/api/fantasy/draft/leaderboard', params={'system': system}).json()
    expected, meta = value_hitters(frame.sort_values(ranking, ascending=False).head(500))
    assert len(body['rows']) == 500
    assert body['valuation'] == meta
    actual = pd.DataFrame(body['rows'])
    assert actual.IDfg.tolist() == expected.IDfg.tolist()
    for column in VALUE_COLUMNS:
        assert actual[column].tolist() == pytest.approx(expected[column].tolist(), abs=0.00005)
    assert actual.percentile_R.min() == actual.points_value.min() == 0
    assert actual.percentile_R.max() == actual.points_value.max() == 100
    assert len(frame) == 2000 and 'points_value' not in frame


@pytest.mark.parametrize('season', [2025, 2026])
def test_actual_season_uses_projection_table_and_values(client, data, monkeypatch, season):
    frame = pd.DataFrame({
        'IDfg': range(600), 'Name': [f'Player {i}' for i in range(600)],
        'WAR': range(600), 'PA': 600, 'AB': 500, 'AVG': .280,
        **{stat: range(600) for stat in ['R', 'HR', 'RBI', 'SB', 'H', '2B', '3B', 'BB', 'HBP']},
        '1B': 100,
    })
    monkeypatch.setattr(data, 'projections', lambda *args: frame)
    calls = []

    def snapshot(kind, year):
        calls.append((kind, year))
        return frame, True

    monkeypatch.setattr(data, 'season_snapshot', snapshot)
    projected = client.get('/api/fantasy/draft/leaderboard').json()
    actual = client.get('/api/fantasy/draft/leaderboard', params={'season': season}).json()
    assert calls == [('batting', season)]
    assert actual['rows'] == projected['rows']
    assert len(actual['rows']) == 500
    assert actual['valuation'] == projected['valuation']
    assert actual['source'] == 'actual' and actual['refreshing'] is True
    assert actual['seasons'] == [season]
    columns = {c['key']: c for c in actual['columns']}
    assert columns['HR']['format'] == 'int'
    assert columns['projected_points']['label'] == 'Points total'
    assert projected['source'] == 'projections' and projected['refreshing'] is False


def test_actual_season_empty_and_invalid(client, data, monkeypatch):
    monkeypatch.setattr(data, 'season_snapshot', lambda *args: (pd.DataFrame(), False))
    actual = client.get('/api/fantasy/draft/leaderboard?season=2025').json()
    assert actual['rows'] == [] and actual['seasons'] == [2025]
    assert actual['valuation']['category_players'] == 0
    for season in ['1800', '9999', 'invalid']:
        assert client.get('/api/fantasy/draft/leaderboard', params={'season': season}).status_code == 422


def test_projection_season_from_snapshot_metadata(client, data, monkeypatch):
    frame = pd.DataFrame({'Name': ['Test'], 'PA': [500]})
    frame.attrs['projection_season'] = 2027
    monkeypatch.setattr(data, 'projections', lambda *args: frame)
    body = client.get('/api/research/projections').json()
    assert body['seasons'] == [2027]
    frame['Season'] = 2028
    assert client.get('/api/research/projections').json()['seasons'] == [2028]


@pytest.mark.parametrize('kind', ['bat', 'pit'])
def test_shared_valuations_default_atc(client, data, monkeypatch, kind):
    frame = pd.DataFrame({
        'IP': [180., 180., 180.], 'W': [15, 10, 5], 'SV': [3, 2, 1],
        'SO': [220, 180, 140], 'ERA': [2, 3, 4], 'WHIP': [1, 1.2, 1.4],
        'H': [120, 150, 180], 'ER': [40, 60, 80],
        'PA': [600, 500, 400], 'AB': [500, 400, 300],
        'R': [100, 80, 60], 'HR': [40, 30, 20], 'RBI': [110, 90, 70],
        'SB': [20, 15, 10], 'AVG': [.300, .280, .260],
        '1B': [90, 80, 70], '2B': [30, 20, 10], '3B': [3, 2, 1],
        'BB': [70, 60, 50], 'HBP': [5, 4, 3]})
    calls = []
    def projections(k, system):
        calls.append((k, system))
        return frame
    monkeypatch.setattr(data, 'projections', projections)
    response = client.get('/api/fantasy/draft/leaderboard', params={'kind': kind})
    assert response.status_code == 200
    assert calls == [(kind, 'atc')]
    body = response.json()
    assert body['valuation']['category_players'] == 3
    columns = {c['key']: c for c in body['columns']}
    for scoring in ('h2h', 'roto', 'points'):
        assert columns[f'{scoring}_zscore']['format'] == 'dec2'
        assert columns[f'{scoring}_z_rank']['format'] == 'int'
        assert body['rows'][0][f'{scoring}_value'] == 100
        assert body['rows'][0][f'{scoring}_zscore'] > 0


@pytest.mark.parametrize('endpoint', ['rankings', 'projections', 'targets', 'adp', 'value'])
def test_retired_draft_endpoints(client, endpoint):
    assert client.get(f'/api/fantasy/draft/{endpoint}').status_code == 404


def test_stat_scale_uses_full_eligible_pool_before_limit(client):
    params = {'season': 1927, 'scale': 'percentile', 'limit': 1}
    result = client.get('/api/research/leaderboards/batting', params=params).json()
    assert result['rows'][0]['HR'] == 75
    assert result['rows'][0]['Age'] == 32
    params['min_pa'] = 0
    result = client.get('/api/research/leaderboards/batting', params=params).json()
    assert result['rows'][0]['HR'] == pytest.approx(100 * 2.5 / 3)
    params['scale'] = 'zscore'
    params.pop('min_pa')
    assert client.get('/api/research/leaderboards/batting', params=params).json()['rows'][0]['HR'] == 1
    params['scale'] = 'invalid'
    assert client.get('/api/research/leaderboards/batting', params=params).status_code == 422
