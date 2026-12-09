import html
import json
from datetime import timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers import prospects
from bball.research.pipeline import birth_date, match_player, report
from bball.retrievers.pipeline import parse_board


def page(season=2026, group='top100', bios=None):
    bios = bios if bios is not None else [
        {'contentTitle': '2025', 'contentText': '<p>Scouting grades: Hit: 40 | Overall: 45</p><p>Old report.</p>'},
        {'contentTitle': '2026', 'contentText': '<p>Video scouting report »</p><p><strong>Scouting grades:</strong> Hit: 55 | Power: 60 | Overall: 60</p><p>First &amp; second.</p><p>Next paragraph.<script>alert(1)</script></p>'},
        {'contentTitle': 'international', 'contentText': '<p>Not the season report.</p>'},
    ]
    payload = {
        'ROOT_QUERY': {f'getPlayerRankingsFromSelection({{"limit":100,"slug":"sel-pr-{season}-{group}"}})': [
            {'rank': 7, 'playerEntity': {'player': {'__ref': 'Person:123'}, 'position': 'SS', 'eta': '2027', 'prospectBio': bios}}
        ]},
        'Person:123': {'id': 123, 'useName': 'José', 'useLastName': 'Test', 'birthDate': '2006-05-23', 'nameSlug': 'jose-test-123', 'activeRoster': {'__ref': 'Team:999'}},
        'Team:999': {'id': 999, 'parentOrgId': 140},
    }
    state = {'appName': 'prospects-production', 'context': {'year': str(season), 'list': group}, 'payload': payload}
    return f'<span data-init-state="{html.escape(json.dumps(state), quote=True)}"></span>'


def test_parse_exact_season_plain_text_and_grades():
    row = parse_board(page(), 2026).iloc[0]
    assert row.mlbam_id == 123 and row.Team == 'TEX'
    assert row.overall_rank == 7 and row.org_rank is None
    assert row.overall_grade == 60 and row.grades == {'Hit': 55, 'Power': 60}
    assert row.scouting_report == 'First & second.\n\nNext paragraph.'
    assert row.source_url.endswith('/2026/top100/jose-test-123')
    assert row.ETA == '2027'
    org = parse_board(page(group='rangers'), 2026, 'rangers').iloc[0]
    assert org.org_rank == 7 and org.overall_rank is None


def test_no_report_does_not_borrow_another_year_and_schema_is_validated():
    row = parse_board(page(bios=[{'contentTitle': '2025', 'contentText': '<p>Scouting grades: Overall: 70</p><p>Old.</p>'}]), 2026).iloc[0]
    assert row.scouting_report is None and row.overall_grade is None and row.grades == {}
    for source, season, group in [(page(), 2025, 'top100'), (page(), 2026, 'rangers'), ('<html>Unavailable</html>', 2026, 'top100')]:
        with pytest.raises(ValueError):
            parse_board(source, season, group)


def test_matching_ids_names_dates_and_ambiguity(store):
    frame = parse_board(page(), 2026)
    player = {'Name': 'Jose Test', 'Team': 'TEX'}
    assert match_player(player, frame, store)[1] == 'name_organization'
    assert match_player({**player, 'Team': 'SEA'}, frame, store)[0] is None
    assert match_player({**player, 'birth_date': '2006-05-23', 'Team': 'SEA'}, frame, store)[1] == 'name_birth_date'
    assert match_player({**player, 'birth_date': '2006-05-24'}, frame, store)[0] is None
    assert match_player({**player, 'mlbam_id': 999}, frame, store)[0] is None
    assert match_player({'Name': 'Different name', 'mlbam_id': 123}, frame, store)[1] == 'mlbam_id'
    duplicate = pd.concat([frame, frame.assign(mlbam_id=456)], ignore_index=True)
    assert match_player(player, duplicate, store) == (None, 'ambiguous')
    store.save('chadwick', 'register', 'all', pd.DataFrame({'IDfg': [10], 'mlbam_id': [123]}))
    assert match_player({**player, 'source_path': '/players/test/10/stats'}, frame, store)[1] == 'mlbam_id'
    assert birth_date('38860') == '2006-05-23'


def test_service_merges_ranks_and_cache(data, monkeypatch):
    calls = []
    def fetch(season, group):
        calls.append(group)
        return parse_board(page(group=group), season, group)
    monkeypatch.setattr('bball.retrievers.pipeline.board', fetch)
    result = report(data, {'Name': 'Jose Test', 'Team': 'TEX'}, 2026)
    assert result['status'] == 'available'
    assert result['player']['overall_rank'] == result['player']['org_rank'] == 7
    assert result['retrieved_at']['top100']
    report(data, {'Name': 'Jose Test', 'Team': 'TEX'}, 2026)
    assert calls == ['top100', 'rangers']


def test_api_provider_errors_missing_and_success(data, monkeypatch):
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    monkeypatch.setattr(data, 'prospects', lambda season: pd.DataFrame([{'prospect_id': 'sa1', 'Name': 'Jose Test', 'Team': 'TEX'}]))
    monkeypatch.setattr(data, 'pipeline_prospects', lambda season, group: parse_board(page(group=group), season, group))
    with TestClient(app) as client:
        url = '/api/research/prospects/players/sa1/pipeline?season=2026'
        response = client.get(url)
        assert response.status_code == 200
        assert response.json()['player']['grades']['Hit'] == 55
        assert response.json()['provider'] == 'mlb_pipeline'
        assert client.get('/api/research/prospects/players/missing/pipeline').status_code == 404
        assert client.get('/api/research/prospects/players/sa1/pipeline?season=1900').status_code == 422
        monkeypatch.setattr(data, 'pipeline_prospects', lambda *args: pd.DataFrame())
        assert client.get(url).json()['status'] == 'not_found'
        def unavailable(*args):
            raise ValueError('Provider unavailable')
        monkeypatch.setattr(data, 'pipeline_prospects', unavailable)
        assert client.get(url).status_code == 502


def test_stale_cache_survives_provider_failure(data, monkeypatch):
    data.store.save('mlb', 'pipeline', '2026_top100', parse_board(page(), 2026))
    data.stale_after = timedelta(0)
    monkeypatch.setattr('bball.retrievers.pipeline.board', lambda *args: (_ for _ in ()).throw(ValueError('Unavailable')))
    # Explicitly age the snapshot past this provider's 12-hour cache.
    import os
    import time
    path = data.store.path('mlb', 'pipeline', '2026_top100')
    os.utime(path, (time.time() - 90000, time.time() - 90000))
    assert data.pipeline_prospects(2026).iloc[0].overall_grade == 60


def test_pitching_grades_and_missing_overall():
    row = parse_board(page(bios=[{'contentTitle': '2026', 'contentText': '<p>Scouting grades: Fastball: 65 | Slider: 60 | Changeup: 45 | Control: 50</p><p>Pitching report.</p>'}]), 2026).iloc[0]
    assert row.grades == {'Fastball': 65, 'Slider': 60, 'Changeup': 45, 'Control': 50}
    assert row.overall_grade is None


def test_saved_watchlist_can_match_without_current_fangraphs_board(data, monkeypatch):
    from bball.research import watchlist
    watchlist.save(data.store, 'sa1', {'season': 2026, 'player': {'Name': 'Jose Test', 'Team': 'TEX', 'prospect_id': 'sa1'}})
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    monkeypatch.setattr(data, 'prospects', lambda season: (_ for _ in ()).throw(AssertionError('Must use saved player')))
    monkeypatch.setattr(data, 'pipeline_prospects', lambda season, group: parse_board(page(group=group), season, group))
    with TestClient(app) as client:
        response = client.get('/api/research/prospects/players/sa1/pipeline?season=2026&list_id=prospects')
        assert response.status_code == 200
        assert response.json()['status'] == 'available'


def test_bulk_grades_fetch_each_board_once_without_guessing(data, monkeypatch):
    from bball.research.pipeline import grade_rows
    calls = []
    def fetch(season, group):
        calls.append((season, group))
        return parse_board(page(group=group), season, group)
    monkeypatch.setattr(data, 'pipeline_prospects', fetch)
    players = [{'prospect_id': 'a', 'Name': 'Jose Test', 'Team': 'TEX'},
               {'prospect_id': 'b', 'Name': 'Unknown Player', 'Team': 'TEX'}]
    result = grade_rows(data, players, 2026)
    assert sorted(calls) == [(2026, 'rangers'), (2026, 'top100')]
    assert result['a']['player']['overall_grade'] == 60
    assert result['a']['player']['grades']['Hit'] == 55
    assert result['a']['player']['overall_rank'] == 7
    assert result['a']['player']['org_rank'] == 7
    assert result['b'] == {'status': 'not_found', 'player': None}


def test_bulk_grade_api_and_provider_failure(data, monkeypatch):
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    monkeypatch.setattr(data, 'prospects', lambda season: pd.DataFrame([{'prospect_id': 'sa1', 'Name': 'Jose Test', 'Team': 'TEX'}]))
    monkeypatch.setattr(data, 'pipeline_prospects', lambda season, group: parse_board(page(group=group), season, group))
    with TestClient(app) as client:
        result = client.get('/api/research/prospects/pipeline-grades?season=2026')
        assert result.status_code == 200
        assert result.json()['rows']['sa1']['player']['grades'] == {'Hit': 55, 'Power': 60}
        assert client.get('/api/research/prospects/pipeline-grades?season=1900').status_code == 422
        assert client.get('/api/research/prospects/pipeline-grades?list_id=missing').status_code == 404
        def unavailable(*args):
            raise ValueError('Unavailable')
        monkeypatch.setattr(data, 'pipeline_prospects', unavailable)
        assert client.get('/api/research/prospects/pipeline-grades?season=2026').json()['rows']['sa1'] == {'status': 'unavailable', 'player': None}


def test_bulk_watchlist_uses_saved_season_and_identity(data, monkeypatch):
    from bball.research import watchlist
    watchlist.save(data.store, 'sa1', {'season': 2025, 'player': {'Name': 'Jose Test', 'Team': 'TEX', 'prospect_id': 'sa1'}})
    monkeypatch.setattr(prospects, 'get_data', lambda: data)
    calls = []
    def fetch(season, group):
        calls.append(season)
        return parse_board(page(season=season, group=group), season, group)
    monkeypatch.setattr(data, 'pipeline_prospects', fetch)
    monkeypatch.setattr(data, 'prospects', lambda *args: (_ for _ in ()).throw(AssertionError('Must use saved identity')))
    with TestClient(app) as client:
        result = client.get('/api/research/prospects/pipeline-grades?list_id=prospects')
        assert result.status_code == 200
        assert result.json()['rows']['sa1']['player']['overall_grade'] == 45
        assert calls == [2025, 2025]
