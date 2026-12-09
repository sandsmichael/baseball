from types import SimpleNamespace
import pandas as pd
import pytest
from api.player_release import summarize, release


def test_measured_distance_is_not_replaced_by_extension_estimate():
    result = summarize(pd.DataFrame({'release_extension': [6, 7], 'release_pos_y': [54.45, 53.45]}))
    assert result['extension'] == 6.5
    assert result['distance'] == pytest.approx(53.95)
    assert not result['distance_derived']
    assert result['distance_pitches'] == 2


def test_distance_fallback_and_independent_missing_values():
    result = summarize(pd.DataFrame({'release_extension': [6, None, float('inf'), -5]}))
    assert result['extension'] == 6 and result['distance'] == 54.5
    assert result['distance_derived'] and result['extension_pitches'] == 1
    result = summarize(pd.DataFrame({'release_pos_y': [54, None]}))
    assert result['extension'] is None and result['distance'] == 54
    assert summarize(pd.DataFrame())['distance'] is None


def test_release_uses_only_requested_player_season_and_regular_season():
    frame = pd.DataFrame([
        dict(pitcher=5, game_year=2026, game_type='R', pitch_type='SL', release_extension=6, release_pos_y=54.5),
        dict(pitcher=5, game_year=2026, game_type='R', pitch_type='ST', release_extension=7, release_pos_y=53.5),
        dict(pitcher=5, game_year=2026, game_type='S', pitch_type='SL', release_extension=9, release_pos_y=51.5),
        dict(pitcher=5, game_year=2025, game_type='R', pitch_type='SL', release_extension=9, release_pos_y=51.5),
        dict(pitcher=6, game_year=2026, game_type='R', pitch_type='SL', release_extension=9, release_pos_y=51.5),
    ])
    fake = SimpleNamespace(_resolve=lambda _: {'mlbam_id': 5}, _cached=lambda *args, **kwargs: frame)
    result = release(fake, 1, 2026)
    assert result['overall']['extension'] == 6.5
    assert result['pitches']['SLO']['extension'] == 6
    assert result['pitches']['ST']['extension'] == 7
    assert result['pitches']['SL']['extension'] == 6.5
    assert result['pitches']['FA']['extension'] is None


def test_no_id_or_tracking_era_does_not_fetch():
    fake = SimpleNamespace(_resolve=lambda _: {'mlbam_id': None})
    assert release(fake, 1, 2026)['overall']['distance'] is None
    fake = SimpleNamespace(_resolve=lambda _: {'mlbam_id': 5})
    assert release(fake, 1, 1910)['overall']['distance'] is None
