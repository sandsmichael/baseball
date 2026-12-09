import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from api.main import app
from api.routers import prospects, research
from bball.retrievers import mlb, player_history as source
from bball.research import player_history


def split(year, sport, team=10, **stats):
    return {'season': str(year), 'sport': {'id': sport}, 'team': {'id': team, 'name': f'Team {team}'} if team else {},
            'league': {'name': 'Test League'}, 'gameType': 'R', 'stat': stats}


def group(kind, rows):
    return {'stats': [{'group': {'displayName': kind}, 'splits': rows}]}


@pytest.fixture
def history_client(data, monkeypatch):
    board = pd.DataFrame([{'prospect_id': 'p1', 'Name': 'Jane Doe', 'birth_date': '2003-04-05', 'mlbam_id': 123, 'Team': 'SEA'}])
    monkeypatch.setattr(data, 'prospects', lambda *args: board)
    monkeypatch.setattr(data, '_resolve', lambda *args: pd.Series({'mlbam_id': 123}))
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    monkeypatch.setattr(research, 'get_data', lambda: data)
    calls = []
    def get(path, **params):
        calls.append((path, params))
        sport = params['sportId']
        if sport == 14:
            return group('hitting', [split(2022, 14, plateAppearances=100, avg='.300', baseOnBalls=10, strikeOuts=20),
                                      split(2023, 14, plateAppearances=200, avg='.250')])
        if sport == 12:
            return group('hitting', [split(2023, 12, plateAppearances=150, avg='.280')])
        if sport == 11:
            return group('pitching', [split(2024, 11, inningsPitched='12.2', era='2.13', strikeOuts=20)])
        if sport == 1:
            return group('hitting', [split(2025, 1, plateAppearances=300, avg='.240'),
                                      split(2026, 1, plateAppearances=400, avg='.260')])
        return {'stats': []}
    monkeypatch.setattr(mlb, 'get', get)
    with TestClient(app) as client:
        yield client, calls


def test_prospect_history_keeps_every_year_and_level_with_source_rates(history_client):
    client, calls = history_client
    response = client.get('/api/research/prospects/players/p1/stats-history?season=2026')
    assert response.status_code == 200
    data = response.json()
    bat = data['stats']['bat']['rows']
    assert [(r['Season'], r['Level']) for r in bat] == [(2022, 'A'), (2023, 'A'), (2023, 'AA'), (2025, 'MLB'), (2026, 'MLB')]
    assert bat[0]['AVG'] == .300 and bat[1]['AVG'] == .250
    assert bat[0]['BB%'] == .10 and bat[0]['K%'] == .20
    assert bat[1]['BB%'] is None
    assert bat[0]['League'] == 'Test League' and bat[0]['Team'] == 'Team 10'
    assert data['stats']['pit']['rows'][0]['IP'] == 12.2
    assert data['updated_at'] and data['source_url'].endswith('/123')
    assert len(calls) == 7
    assert all(params['gameType'] == 'R' for _, params in calls)
    # A second visit and the major-league player page reuse the exact history cache.
    client.get('/api/research/prospects/players/p1/stats-history?season=2026')
    result = client.get('/api/research/players/42/stats-history').json()
    assert result['stats'] == data['stats']
    assert len(calls) == 7


def test_selected_prospect_year_excludes_future_seasons(history_client):
    client, _ = history_client
    result = client.get('/api/research/prospects/players/p1/stats-history?season=2023').json()
    assert [row['Season'] for row in result['stats']['bat']['rows']] == [2022, 2023, 2023]
    assert result['stats']['pit']['rows'] == []
    assert client.get('/api/research/prospects/players/p1/stats-history?season=1900').status_code == 422
    assert client.get('/api/research/prospects/players/missing/stats-history').status_code == 404


def test_history_omits_redundant_totals_postseason_and_wrong_levels():
    rows = [split(2024, 12, 10, avg='.200'), split(2024, 12, 11, avg='.400'),
            split(2024, 12, None, avg='.300'),
            {**split(2024, 12, 12, avg='.900'), 'gameType': 'P'}, split(2024, 1, 13, avg='.700')]
    parsed = source.parse_history(group('hitting', rows), 12)
    assert [(r['Team'], r['AVG']) for r in parsed] == [('Team 10', .2), ('Team 11', .4)]
    assert source.parse_history(group('hitting', [split(2024, 12, None, avg='.300')]), 12)[0]['Team'] == 'All teams'


def test_history_identity_requires_unique_match_and_checks_birth_date(data, monkeypatch):
    people = [{'id': 1, 'fullName': 'Jane Doe', 'birthDate': '2001-01-01'},
              {'id': 2, 'fullName': 'Jane Doe', 'birthDate': '2003-04-05'}]
    monkeypatch.setattr(mlb, 'get', lambda *args, **kwargs: {'people': people})
    assert player_history.resolve_prospect(data, {'Name': 'Jane Doe'}) is None
    assert player_history.resolve_prospect(data, {'Name': 'Jane Doe', 'birth_date': '2003-04-05'}) == 2
    assert player_history.resolve_prospect(data, {'Name': 'Jane Doe', 'birth_date': '1990-01-01'}) is None
    assert player_history.resolve_prospect(data, {'Name': 'Jane Doe', 'mlbam_id': 3}) == 3


def test_provider_failure_is_visible_without_breaking_profile(history_client, monkeypatch):
    client, _ = history_client
    def fail(*args, **kwargs):
        raise requests.ConnectionError('offline')
    monkeypatch.setattr(mlb, 'get', fail)
    response = client.get('/api/research/prospects/players/p1/stats-history')
    assert response.status_code == 503
    assert 'temporarily unavailable' in response.json()['detail']


def test_saved_prospect_history_uses_saved_identity(history_client, data, monkeypatch):
    from bball.research import watchlist
    client, _ = history_client
    watchlist.save(data.store, 'p1', {'season': 2023, 'player': {'Name': 'Jane Doe', 'mlbam_id': 123}})
    monkeypatch.setattr(data, 'prospects', lambda *args: pytest.fail('Saved identity should not need a current board'))
    response = client.get('/api/research/prospects/players/p1/stats-history?list_id=prospects')
    assert response.status_code == 200
    assert max(row['Season'] for row in response.json()['stats']['bat']['rows']) == 2023
