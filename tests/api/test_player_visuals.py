from types import SimpleNamespace
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.routers import research
from api.player_visuals import pitch_rows, pitching_visuals


def sample(**extra):
    return {'IDfg': 1, 'Throws': 'R', 'Pitches': 100, 'pfxFA%': .6, 'pfxvFA': 96,
            'pfxaaFA': 50, 'pfxFA-X': -10, 'pfxFA-Z': 15, 'sp_stuff': 115, 'sp_s_FF': 120,
            'pfxSL%': .4, 'pfxvSL': 85, 'pfxaaSL': 40, 'pfxSL-X': 5, 'pfxSL-Z': 0, **extra}


def test_pitch_volume_weighted_same_hand_benchmark_and_angle():
    player = sample()
    pool = pd.DataFrame([player, sample(IDfg=2, Pitches=300, **{'pfxFA-X': -6}),
                         sample(IDfg=3, Throws='L', **{'pfxFA-X': 99})])
    result = pitching_visuals(pool, player)
    assert result['arm_angle'] == pytest.approx(46)
    assert result['arm_angle_coverage'] == pytest.approx(1)
    pitch = result['pitches'][0]
    assert pitch['mlb']['horizontal'] == pytest.approx(-7)
    assert pitch['mlb']['horizontal_pitchers'] == 2
    assert pitch['stuff'] == 120 and result['stuff'] == 115
    assert result['pitches'][1]['vertical'] == 0  # Zero movement is valid.


def test_missing_data_and_unknown_hand_remain_missing():
    row = sample(Throws=None, pfxaaFA=float('nan'), pfxaaSL=None)
    result = pitching_visuals(pd.DataFrame([row]), row)
    assert result['arm_angle'] is None and result['arm_angle_coverage'] == 0
    assert result['pitches'][0]['mlb']['horizontal'] is None
    assert result['location'] is None


def test_pitch_subtypes_do_not_duplicate_parent_usage_or_stuff():
    row = sample(**{'pfxSLO%': .3, 'pfxST%': .1, 'pfxvST': 82, 'sp_s_SL': 123})
    pitches = pitch_rows(row)
    assert [p['key'] for p in pitches] == ['FA', 'SLO', 'ST']
    assert sum(p['usage'] for p in pitches) == pytest.approx(1)
    assert pitches[-1]['velocity'] == 82 and pitches[-1]['stuff'] is None
    row['pfxST%'] = None
    assert [p['key'] for p in pitch_rows(row)] == ['FA', 'SL']


def test_visuals_endpoint_raw_measurements_and_empty_season(monkeypatch):
    fake = SimpleNamespace(_resolve=lambda _: {'IDfg': 1, 'mlbam_id': 10},
        season_snapshot=lambda kind, year: (pd.DataFrame([sample()] if year == 2026 else []), False))
    monkeypatch.setattr(research, 'get_data', lambda: fake)
    with TestClient(app) as client:
        result = client.get('/api/research/players/1/visuals?season=2026').json()
        assert result['available'] and result['pitches'][0]['velocity'] == 96
        assert client.get('/api/research/players/1/visuals?season=2025').json()['available'] is False
        assert client.get('/api/research/players/1/visuals?season=2026&kind=bad').status_code == 422


def test_hitter_graphics_preserve_missing_rates(monkeypatch):
    fake = SimpleNamespace(_resolve=lambda _: {'IDfg': 1}, season_snapshot=lambda *args:
                           (pd.DataFrame([{'IDfg': 1, 'Bats': 'L', 'Pull%': .4, 'Cent%': .35, 'Oppo%': .25, 'BB%': 0}]), False))
    monkeypatch.setattr(research, 'get_data', lambda: fake)
    with TestClient(app) as client:
        result = client.get('/api/research/players/1/visuals?season=2026&kind=batting').json()
        assert result['directions']['Pull%'] == .4 and result['contact']['BB%'] == 0
        assert result['contact']['HardHit%'] is None
