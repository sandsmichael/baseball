from datetime import date

import pytest
import requests
from fastapi.testclient import TestClient

from api.main import create_app
from api.cache import cache
from bball.research import offseason as o


@pytest.fixture
def client():
    cache.clear()
    return TestClient(create_app())


def test_schedule_preserves_missing_scores_and_live_status(monkeypatch):
    def get(path, **params):
        assert params['leagueId'] == 131
        assert params['sportId'] == 17
        return {'dates': [{'games': [{'gamePk': 10, 'gameDate': '2026-11-09T23:00:00Z',
            'status': {'detailedState': 'In Progress', 'abstractGameState': 'Live'},
            'teams': {'away': {'team': {'name': 'Away'}, 'score': 0}, 'home': {'team': {'name': 'Home'}}},
            'linescore': {'inningState': 'Top', 'currentInningOrdinal': '2nd'}}]}]}
    monkeypatch.setattr(o, 'get', get)
    game = o.schedule(o.LEAGUES[0], date(2026, 11, 9))['games'][0]
    assert game['live'] and game['inning'] == 'Top 2nd'
    assert game['teams'][0]['score'] == 0
    assert game['teams'][1]['score'] is None


def test_stats_paginates_and_scopes_league_season(monkeypatch):
    offsets = []
    def get(path, **params):
        assert params['leagueIds'] == 125 and params['sportIds'] == 23
        assert params['season'] == 2025 and params['gameType'] == 'P'
        offsets.append(params['offset'])
        return {'stats': [{'totalSplits': 2, 'splits': [{'player': {'id': params['offset'], 'fullName': 'Test'}, 'stat': {'avg': '.300'}}]}]}
    monkeypatch.setattr(o, 'get', get)
    rows = o.stats(o.LEAGUES[6], 2025, 'hitting', 'P')['rows']
    assert offsets == [0, 1] and len(rows) == 2


def test_catalog_uses_source_cross_year_season(monkeypatch):
    monkeypatch.setattr(o, 'get', lambda *a, **k: {'leagues': [{'id': 131, 'season': '2025', 'seasonState': 'postseason'}]})
    assert o.catalog()['leagues'][0]['season'] == 2025


def test_game_stats_do_not_use_season_stats(monkeypatch):
    monkeypatch.setattr(o, 'get', lambda *a, **k: {'teams': {'away': {'team': {'name': 'Test'}, 'players': {'ID1': {
        'person': {'id': 1, 'fullName': 'Pitcher'}, 'stats': {'pitching': {'inningsPitched': '0.2'}},
        'seasonStats': {'pitching': {'inningsPitched': '40.0'}}}}}}})
    assert o.boxscore(1)['rows'][0]['stats']['inningsPitched'] == '0.2'


def test_invalid_filters_and_unavailable_feed(client, monkeypatch):
    assert client.get('/api/research/offseason/games?league_id=103&day=2026-11-09').status_code == 422
    assert client.get('/api/research/offseason/games?league_id=131&day=bad').status_code == 422
    assert client.get('/api/research/offseason/stats?league_id=131&season=2026&group=bad').status_code == 422
    def fail(*args):
        raise requests.Timeout()
    monkeypatch.setattr(o, 'schedule', fail)
    assert client.get('/api/research/offseason/games?league_id=131&day=2026-11-09').status_code == 502


def test_scoreboard_cache(client, monkeypatch):
    calls = []
    def schedule(*args):
        calls.append(args)
        return {'games': [], 'updated_at': '2026-11-09T00:00:00Z'}
    monkeypatch.setattr(o, 'schedule', schedule)
    for _ in range(2):
        assert client.get('/api/research/offseason/games?league_id=131&day=2026-11-09').status_code == 200
    assert len(calls) == 1
