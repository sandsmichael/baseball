"""Live smoke tests (``pytest -m network``)."""
import pytest

from bball.data import BaseballData

pytestmark = pytest.mark.network


def test_fangraphs_batting(data: BaseballData):
    df = data.batting(1950)
    assert len(df) > 400 and df['mlbam_id'].notna().all()


def test_fangraphs_team_pitching(data: BaseballData):
    assert len(data.team_pitching(2024)) == 30


def test_statcast_batting(data: BaseballData):
    df = data.statcast_batting(2024)
    assert len(df) > 500 and df['mlbam_id'].is_unique
    assert {'est_woba', 'avg_hit_speed', 'sprint_speed', 'avg_bat_speed'} <= set(df.columns)


def test_standings_and_player(data: BaseballData):
    assert len(data.standings(2024)) == 30
    ids = data.search_players('shohei ohtani').iloc[0]
    assert ids['mlbam_id'] == 660271 and ids['IDfg'] == 19755
