import pandas as pd
from fastapi.testclient import TestClient

from api.main import app
from api.routers import research
from bball.research.players import career_totals, CAREER_BATTING


def test_profile_exposes_war_run_components(monkeypatch):
    batting = pd.DataFrame({'Season': [2025, 2026], 'Team': ['STL', 'STL'], 'WAR': [1, 2.7],
                            'Offense': [10, 17.4], 'Defense': [-5, -12.5], 'Fielding': [-2, -5],
                            'Positional': [-3, -7.5], 'PA': [500, 667]})
    empty = pd.DataFrame()
    monkeypatch.setattr(research, 'get_data', lambda: None)
    monkeypatch.setattr(research, 'profile', lambda *args, **kwargs: {
        'name': 'Test Player', 'ids': {'IDfg': 1}, 'bio': {},
        'career': {'batting': career_totals(batting, CAREER_BATTING), 'pitching': {}},
        'batting': batting, 'pitching': empty, 'statcast_batting': empty, 'statcast_pitching': empty,
        'projections': {'bat': empty, 'pit': empty},
    })
    with TestClient(app) as client:
        response = client.get('/api/research/players/1')
    assert response.status_code == 200
    data = response.json()
    assert {'Offense', 'Defense', 'Fielding', 'Positional'} <= {c['key'] for c in data['batting']['columns']}
    assert data['career']['batting']['Offense'] == 27.4
    assert data['career']['batting']['Defense'] == -17.5
    assert data['batting']['rows'][1]['Defense'] == -12.5


def test_unknown_career_components_are_not_zero():
    frame = pd.DataFrame({'Season': [2024, 2025], 'Offense': [float('nan'), float('nan')]})
    assert pd.isna(career_totals(frame, CAREER_BATTING)['Offense'])


def test_profile_scales_against_each_season_population(monkeypatch):
    from types import SimpleNamespace
    empty = pd.DataFrame()
    batting = pd.DataFrame({'Season': [2024, 2025], 'HR': [20, 20]})
    def snapshot(kind, year):
        return pd.DataFrame({'G': [162, 162, 1], 'PA': [600, 600, 1],
                             'HR': [10, 20, 100] if year == 2024 else [20, 30, 100]}), False
    monkeypatch.setattr(research, 'get_data', lambda: SimpleNamespace(season_snapshot=snapshot))
    monkeypatch.setattr(research, 'profile', lambda *args, **kwargs: {
        'name': 'Test', 'ids': {'IDfg': 1}, 'bio': {}, 'career': {},
        'batting': batting, 'pitching': empty, 'statcast_batting': empty, 'statcast_pitching': empty,
        'projections': {'bat': empty, 'pit': empty},
    })
    with TestClient(app) as client:
        response = client.get('/api/research/players/1?scale=percentile')
    assert response.status_code == 200
    assert [r['HR'] for r in response.json()['batting']['rows']] == [75, 25]
