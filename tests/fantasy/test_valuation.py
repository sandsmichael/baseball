import numpy as np
import pandas as pd
import pytest

from bball.fantasy.valuation import percentile, value_hitters


def pool():
    return pd.DataFrame({'PA': [600, 500, 400], 'AB': [500, 400, 300],
                         'R': [100, 80, 60], 'HR': [40, 30, 20], 'RBI': [110, 90, 70],
                         'SB': [20, 15, 10], 'AVG': [.300, .280, .260],
                         '1B': [90, 80, 70], '2B': [30, 20, 10], '3B': [3, 2, 1],
                         'BB': [70, 60, 50], 'HBP': [5, 4, 3]})


def test_values_are_percentiles_and_points_follow_weights():
    result, meta = value_hitters(pool())
    for col in ['h2h_value', 'roto_value', 'points_value']:
        assert result[col].tolist() == [100, 50, 0]
    assert result.loc[0, 'projected_points'] == pytest.approx(
        90*2.6 + 30*5.2 + 3*7.8 + 40*10.4 + 100*1.9 + 110*1.9 + 70*2.6 + 20*4.2 + 5*2.6)
    assert meta['category_players'] == meta['points_players'] == 3
    assert 'auction_value' not in result and 'hitter_rank' not in result


def test_missing_inputs_are_independent_and_not_zero_filled():
    frame = pool()
    frame.loc[0, 'HBP'] = np.nan
    frame.loc[1, 'AVG'] = np.nan
    result, meta = value_hitters(frame)
    assert pd.isna(result.loc[0, 'points_value']) and pd.notna(result.loc[0, 'h2h_value'])
    assert pd.isna(result.loc[1, 'h2h_value']) and pd.notna(result.loc[1, 'points_value'])
    assert meta['points_players'] == meta['category_players'] == 2


def test_roto_uses_avg_impact_while_h2h_uses_raw_average():
    frame = pool()
    frame['AVG'] = [.300, .310, .250]
    frame['AB'] = [500, 10, 400]
    result, _ = value_hitters(frame)
    assert result.loc[1, 'percentile_AVG'] > result.loc[0, 'percentile_AVG']
    assert result.loc[1, 'percentile_AVG_impact'] < result.loc[0, 'percentile_AVG_impact']
    assert result.loc[1, 'h2h_value'] > result.loc[1, 'roto_value']


def test_ties_singleton_empty_and_invalid():
    assert percentile(pd.Series([1, 1, 3])).tolist() == [25, 25, 100]
    assert percentile(pd.Series([3, 3, 3])).tolist() == [50, 50, 50]
    result, _ = value_hitters(pool().iloc[:1])
    assert result.loc[0, 'h2h_value'] == result.loc[0, 'points_value'] == 50
    empty, meta = value_hitters(pd.DataFrame())
    assert empty.empty and meta['category_players'] == meta['points_players'] == 0
    frame = pool()
    frame.loc[0, 'PA'] = 0
    frame['HR'] = frame['HR'].astype(float)
    frame.loc[1, 'HR'] = np.inf
    frame.loc[2, 'SB'] = -1
    result, _ = value_hitters(frame)
    assert result.h2h_value.isna().all() and result.points_value.isna().all()


def test_derive_singles_without_mutating_source():
    frame = pool()
    frame['H'] = frame[['1B', '2B', '3B', 'HR']].sum(axis=1)
    expected, _ = value_hitters(frame)
    frame = frame.drop(columns='1B')
    actual, _ = value_hitters(frame)
    pd.testing.assert_series_equal(actual.projected_points, expected.projected_points)
    assert '1B' not in frame and 'points_value' not in frame


def test_ranks_sort_values_descending_with_ties_and_missing_inputs():
    frame = pd.concat([pool().iloc[[0]], pool()], ignore_index=True)
    result, _ = value_hitters(frame)
    for scoring in ('h2h', 'roto', 'points'):
        assert result[f'{scoring}_rank'].tolist() == [1, 1, 3, 4]
    frame.loc[0, 'HBP'] = np.nan
    frame.loc[1, 'AVG'] = np.nan
    result, _ = value_hitters(frame)
    assert pd.isna(result.loc[0, 'points_rank'])
    assert result.loc[1, 'points_rank'] == 1
    for scoring in ('h2h', 'roto'):
        assert pd.isna(result.loc[1, f'{scoring}_rank'])
        assert result.loc[0, f'{scoring}_rank'] == 1
    singleton, _ = value_hitters(pool().iloc[:1])
    assert singleton.loc[0, 'h2h_rank'] == singleton.loc[0, 'points_rank'] == 1


def test_points_components_use_complete_points_pool_and_derived_singles():
    frame = pool()
    frame.loc[0, 'AVG'] = np.nan  # Still eligible for every points component.
    frame.loc[2, 'HBP'] = np.nan  # Excluded from the entire points pool.
    frame['H'] = frame[['1B', '2B', '3B', 'HR']].sum(axis=1)
    frame = frame.drop(columns='1B')
    result, meta = value_hitters(frame)
    for stat in meta['points_weights']:
        column = f'points_percentile_{stat}'
        assert result.loc[:1, column].tolist() == [100, 0]
        assert pd.isna(result.loc[2, column])
    assert pd.isna(result.loc[0, 'percentile_R'])
    assert result.loc[1, 'percentile_R'] == 100


def test_hitter_zscores_keep_percentiles_and_missing_pools():
    frame = pool()
    frame.loc[0, 'HBP'] = np.nan
    result, _ = value_hitters(frame)
    assert result.z_R.tolist() == pytest.approx([1, 0, -1])
    assert result.h2h_zscore.tolist() == pytest.approx([5, 0, -5])
    assert result.h2h_value.tolist() == [100, 50, 0]
    assert pd.isna(result.loc[0, 'points_zscore'])
    assert result.h2h_z_rank.tolist() == [1, 2, 3]
    constant, _ = value_hitters(pd.concat([pool().iloc[:1]] * 2, ignore_index=True))
    assert constant.h2h_zscore.tolist() == [0, 0]
    assert constant.points_zscore.tolist() == [0, 0]


def pitcher_pool():
    return pd.DataFrame({'IP': [180., 180., 180.], 'W': [15, 10, 5], 'SV': [3, 2, 1],
                         'SO': [220, 180, 140], 'ERA': [2, 3, 4], 'WHIP': [1, 1.2, 1.4],
                         'H': [120, 150, 180], 'BB': [30, 40, 50], 'HBP': [2, 3, 4], 'ER': [40, 60, 80]})


def test_pitcher_rates_points_and_zscores():
    from bball.fantasy.valuation import value_pitchers
    result, meta = value_pitchers(pitcher_pool())
    assert meta['category_players'] == meta['points_players'] == 3
    assert result.h2h_value.tolist() == [100, 50, 0]
    assert result.h2h_zscore.tolist() == pytest.approx([5, 0, -5])
    assert result.roto_zscore.tolist() == pytest.approx([5, 0, -5])
    assert result.points_percentile_H.tolist() == [100, 50, 0]
    assert result.loc[0, 'projected_points'] == pytest.approx(15*8+3*8+220*3+540-120*1.3-30*1.3-2*1.3-40*3)
    assert result.points_z_rank.tolist() == [1, 2, 3]


def test_pitcher_missing_invalid_and_innings_precision():
    from bball.fantasy.valuation import value_pitchers
    frame = pitcher_pool()
    frame.loc[0, 'HBP'] = np.nan
    frame.loc[1, 'WHIP'] = np.nan
    frame.loc[2, 'IP'] = np.inf
    result, meta = value_pitchers(frame, actual=True)
    assert meta['category_players'] == meta['points_players'] == 1
    assert result.loc[0, 'h2h_zscore'] == 0 and pd.isna(result.loc[0, 'points_zscore'])
    assert result.loc[1, 'points_zscore'] == 0 and pd.isna(result.loc[1, 'h2h_zscore'])
    frame = pitcher_pool().iloc[:1].copy()
    frame['IP'] = 180.1
    actual, _ = value_pitchers(frame, actual=True)
    projected, _ = value_pitchers(frame)
    assert actual.loc[0, 'projected_points'] - projected.loc[0, 'projected_points'] == pytest.approx(.7)
    empty, meta = value_pitchers(pd.DataFrame())
    assert empty.empty and meta['points_players'] == 0


def test_pitcher_roto_weights_rate_impact_by_innings():
    from bball.fantasy.valuation import value_pitchers
    frame = pitcher_pool()
    frame['IP'] = [200, 10, 200]
    frame['ERA'] = [2.5, 2, 5]
    frame['WHIP'] = [1.1, 1, 1.6]
    result, _ = value_pitchers(frame)
    assert result.loc[1, 'percentile_ERA'] > result.loc[0, 'percentile_ERA']
    assert result.loc[1, 'z_ERA_impact'] < result.loc[0, 'z_ERA_impact']
