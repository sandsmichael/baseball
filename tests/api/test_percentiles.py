from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import research
from api import projections
from api.serializers import col


@pytest.fixture
def client(monkeypatch):
    batting = pd.DataFrame({
        'Name': ['A', 'B', 'C', 'D', 'E'], 'IDfg': [1, 2, 3, 4, 5],
        'G': [100] * 5, 'PA': [400, 400, 400, 400, 10],
        'HR': [0, 10, 20, 30, 1000], 'AVG': [.2, .25, .3, None, .9],
        'BB%': [.1, .2, .3, .4, .9], 'GB%': [.3] * 5,
        'Swing%': [.5] * 5, 'EV': [90] * 5, 'WAR': [1, 2, 3, 4, 5],
    })
    pitching = pd.DataFrame({'Name': ['A', 'B', 'C'], 'IP': [100, 200, 10], 'ERA': [2, 4, 100], 'WAR': [1, 2, 3]})
    projected = pd.DataFrame({'Name': [f'Player {i}' for i in range(501)], 'PA': [100] * 501,
                              'HR': list(range(501)), 'WAR': list(range(501)), 'Season': [2027] * 501})
    data = SimpleNamespace(season_snapshot=lambda kind, season: (batting if kind == 'batting' else pitching, False),
                           projections=lambda kind, system: projected)
    monkeypatch.setattr(research, 'get_data', lambda: data)
    monkeypatch.setattr(projections, 'get_data', lambda: data)
    with TestClient(app) as client:
        yield client


def by_stat(response):
    assert response.status_code == 200, response.text
    return {row['stat']: row for row in response.json()['rows']}


def test_batting_distribution_uses_qualified_population_and_stat_specific_samples(client):
    response = client.get('/api/research/percentiles/batting?season=2026')
    rows = by_stat(response)
    assert response.json()['population'] == 4
    assert response.json()['min_pa'] == 310
    assert {key: rows['HR'][key] for key in ('p10', 'p25', 'median', 'p75', 'p90', 'mean')} == pytest.approx({
        'p10': 3, 'p25': 7.5, 'median': 15, 'p75': 22.5, 'p90': 27, 'mean': 15,
    })
    assert rows['HR']['format'] == 'dec1'  # Do not round fractional count summaries to integers.
    assert rows['AVG']['count'] == 3
    assert rows['AVG']['mean'] == pytest.approx(.25)
    assert 'Name' not in rows and 'IDfg' not in rows
    assert client.get('/api/research/percentiles/batting?season=2026&min_pa=0').json()['population'] == 5
    assert client.get('/api/research/percentiles/batting?season=2026&min_pa=9999').json()['population'] == 0


def test_pitching_distribution_is_ascending_and_min_ip_is_applied(client):
    result = client.get('/api/research/percentiles/pitching?season=2026')
    rows = by_stat(result)
    assert result.json()['min_ip'] == 100
    assert rows['ERA']['p10'] == pytest.approx(2.2)
    assert rows['ERA']['p90'] == pytest.approx(3.8)
    rows = by_stat(client.get('/api/research/percentiles/pitching?season=2026&min_ip=150'))
    assert rows['ERA']['mean'] == rows['ERA']['median'] == 4
    assert rows['ERA']['count'] == 1


@pytest.mark.parametrize(('group', 'stat'), [
    ('standard', 'HR'), ('advanced', 'BB%'), ('batted_ball', 'GB%'),
    ('plate_discipline', 'Swing%'), ('statcast', 'EV'), ('value', 'WAR'),
])
def test_all_leaderboard_groups(client, group, stat):
    rows = by_stat(client.get(f'/api/research/percentiles/batting?season=2026&group={group}'))
    assert stat in rows


def test_projection_population_is_not_capped_at_500(client):
    result = client.get('/api/research/percentiles/batting?group=projections&system=atc')
    rows = by_stat(result)
    assert result.json()['population'] == 501
    assert result.json()['seasons'] == [2027]
    assert rows['HR']['mean'] == rows['HR']['median'] == 250
    assert 'Season' not in rows
    assert client.get('/api/research/percentiles/batting?group=projections&min_pa=101').json()['population'] == 0
    # Existing projection leaderboard behavior remains capped.
    assert len(client.get('/api/research/projections?kind=bat&system=atc').json()['rows']) == 500


def test_missing_nonfinite_and_tied_values():
    df = pd.DataFrame({'HR': [10, 10, None, float('inf'), float('-inf')], 'AVG': [None] * 5})
    rows = {row['stat']: row for row in research.distribution_rows(df, [col('HR'), col('AVG')])}
    assert rows['HR']['count'] == 2
    assert rows['HR']['p10'] == rows['HR']['p90'] == rows['HR']['mean'] == 10
    assert rows['AVG']['count'] == 0
    assert all(rows['AVG'][key] is None for key in ('p10', 'p25', 'median', 'p75', 'p90', 'mean'))
    assert df['HR'].iloc[3] == float('inf')


@pytest.mark.parametrize('path', [
    'fielding', 'batting?group=bad', 'batting?min_pa=-1', 'pitching?min_ip=-1',
    'batting?season=1800', 'batting?group=projections&system=bad',
])
def test_invalid_filters(client, path):
    assert client.get(f'/api/research/percentiles/{path}').status_code == 422
