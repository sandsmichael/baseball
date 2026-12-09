from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import research


@pytest.fixture
def client(monkeypatch):
    boards = {
        'pitcher_arsenal': pd.DataFrame([
            dict(mlbam_id=1, Name='Same Name', pitch_type='FF', pitch_name='Four-seam', team_name_alt='NYY', pitches=200, pitch_usage=50, whiff_percent=25, ba=.2),
            dict(mlbam_id=1, Name='Same Name', pitch_type='SL', pitch_name='Slider', team_name_alt='NYY', pitches=50, pitch_usage=12.5, whiff_percent=40, ba=.15),
            dict(mlbam_id=2, Name='Same Name', pitch_type='FF', pitch_name='Four-seam', team_name_alt='BOS', pitches=150, pitch_usage=60, whiff_percent=20, ba=.3),
            dict(mlbam_id=3, Name='No measurements', pitch_type='ST', pitch_name='Sweeper', pitches=120, pitch_usage=30),
        ]),
        'pitcher_velo': pd.DataFrame([dict(mlbam_id=1, ff_avg_speed=98, sl_avg_speed=86), dict(mlbam_id=2, ff_avg_speed=93, sl_avg_speed=81)]),
        'pitcher_spin': pd.DataFrame([dict(mlbam_id=1, ff_avg_spin=2400, sl_avg_spin=2700), dict(mlbam_id=2, ff_avg_spin=2200, sl_avg_spin=2500)]),
        'pitching': pd.DataFrame([dict(Name='Pitcher', IDfg=1, IP=100, FBv=95.5, SLv=85, sp_s_FF=110, sp_stuff=105)]),
    }
    monkeypatch.setattr(research, 'get_data', lambda: SimpleNamespace(season_snapshot=lambda name, season: (boards[name], name == 'pitcher_spin')))
    with TestClient(app) as c:
        yield c


def test_arsenal_identity_pitch_join_and_percentages(client):
    payload = client.get('/api/research/pitch-arsenal?season=2026').json()
    assert len(payload['rows']) == 3
    first, second, missing = payload['rows']
    assert (first['velocity'], first['spin']) == (98, 2400)
    assert (second['velocity'], second['spin']) == (93, 2200)
    assert missing['velocity'] is None and missing['spin'] is None
    assert first['pitch_usage'] == .5 and first['whiff_percent'] == .25 and first['ba'] == .2
    assert payload['refreshing'] is True
    assert len(payload['pitch_types']) == 3


def test_pitch_filter_and_minimum(client):
    result = client.get('/api/research/pitch-arsenal?season=2026&pitch_type=SL&min_pitches=50').json()
    assert len(result['rows']) == 1
    assert result['rows'][0]['velocity'] == 86
    assert len(result['pitch_types']) == 3
    assert client.get('/api/research/pitch-arsenal?season=2026&pitch_type=SL&min_pitches=51').json()['rows'] == []
    assert client.get('/api/research/pitch-arsenal?season=2014').status_code == 422
    assert client.get('/api/research/pitch-arsenal?min_pitches=-1').status_code == 422
    assert client.get('/api/research/pitch-arsenal?pitch_type=bad').status_code == 422


def test_pitching_groups(client):
    for group, stat in [('velocity', 'FBv'), ('pitch_quality', 'sp_s_FF')]:
        response = client.get(f'/api/research/leaderboards/pitching?season=2026&min_ip=0&group={group}')
        assert response.status_code == 200
        result = response.json()
        assert stat in [c['key'] for c in result['columns']]
        assert result['rows'][0][stat] > 0
    assert client.get('/api/research/leaderboards/batting?group=velocity').status_code == 422


def test_empty_boards(monkeypatch):
    monkeypatch.setattr(research, 'get_data', lambda: SimpleNamespace(season_snapshot=lambda *args: (pd.DataFrame(), False)))
    with TestClient(app) as client:
        response = client.get('/api/research/pitch-arsenal?season=2026')
    assert response.status_code == 200
    assert response.json()['rows'] == [] and response.json()['pitch_types'] == []
