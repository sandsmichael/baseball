import pandas as pd
import pytest

from bball.fantasy import scoring


def batters() -> pd.DataFrame:
    return pd.DataFrame({
        'Name': ['A', 'B', 'C', 'D'],
        'PA': [600, 550, 120, 50],
        'AB': [540, 500, 100, 45],
        'R': [100, 80, 15, 5], 'HR': [40, 20, 3, 1], 'RBI': [110, 70, 12, 4], 'SB': [10, 30, 1, None],
        'AVG': [0.300, 0.260, 0.250, 0.200],
        '1B': [100, 90, 18, 7], '2B': [30, 25, 4, 1], '3B': [2, 5, 0, 0],
        'BB': [80, 50, 10, 3], 'HBP': [5, 3, 1, 0],
    })


def pitchers() -> pd.DataFrame:
    return pd.DataFrame({
        'Name': ['P1', 'P2', 'P3'],
        'IP': [200.1, 180.2, 60.0], 'G': [32, 30, 60], 'GS': [32, 30, 0],
        'W': [15, 10, 4], 'SV': [0, 0, 30], 'SO': [220, 170, 70],
        'ERA': [2.80, 3.90, 3.00], 'WHIP': [1.00, 1.25, 1.10],
        'H': [150, 170, 45], 'BB': [50, 55, 20], 'HBP': [5, 6, 2], 'ER': [62, 78, 20],
    })


def test_zscore_constant_series_is_zero():
    assert scoring.zscore(pd.Series([3.0, 3.0, 3.0])).tolist() == [0.0, 0.0, 0.0]


def test_zscore_standardizes():
    z = scoring.zscore(pd.Series([1.0, 2.0, 3.0]))
    assert z.tolist() == pytest.approx([-1.0, 0.0, 1.0])


@pytest.mark.parametrize('ip, outs', [(195.1, 586), (195.2, 587), (195.0, 585), (195.333, 586), (188.109, 564)])
def test_ip_to_outs_handles_notation_and_decimals(ip, outs):
    assert scoring.ip_to_outs(pd.Series([ip])).iat[0] == outs


def test_pitcher_role():
    assert scoring.pitcher_role(pitchers()).tolist() == ['SP', 'SP', 'RP']


def test_categories_avg_weighted_by_at_bats():
    df = batters().iloc[:3]
    scored = scoring.score_batters(df, 'categories')
    excess = (df['AVG'] - df['AVG'].mean()) * df['AB']
    assert scored['z_AVG'].tolist() == pytest.approx(scoring.zscore(excess).tolist())
    z_cols = [f'z_{c}' for c in scoring.YAHOO_SCORING['categories']['batting']]
    assert scored['fantasy_score'].tolist() == pytest.approx(scored[z_cols].sum(axis=1).tolist())
    assert (scored['player_type'] == 'batter').all()


def test_categories_era_whip_lower_is_better_and_ip_weighted():
    scored = scoring.score_pitchers(pitchers(), 'roto')
    assert scored.loc[0, 'z_ERA'] > scored.loc[1, 'z_ERA']
    assert scored.loc[0, 'z_WHIP'] > scored.loc[1, 'z_WHIP']
    p = pitchers()
    runs_saved = (p['ERA'].mean() - p['ERA']) * p['IP'] / 9
    assert scored['z_ERA'].tolist() == pytest.approx(scoring.zscore(runs_saved).tolist())


def test_points_scoring():
    bat = scoring.score_batters(batters(), 'points')
    w = scoring.YAHOO_SCORING['points']['batting']
    expected = sum(batters().loc[0, s] * v for s, v in w.items())
    assert bat.loc[0, 'fantasy_score'] == pytest.approx(expected)

    pit = scoring.score_pitchers(pitchers(), 'points')
    assert pit.loc[0, 'Outs'] == 601
    assert pit.loc[0, 'pts_ER'] == pytest.approx(-3.0 * 62)


def test_missing_counting_stat_scores_zero():
    df = batters().drop(columns='HBP')
    assert (scoring.score_batters(df, 'points')['pts_HBP'] == 0).all()


def test_rank_filters_sorts_and_indexes():
    ranked = scoring.rank(batters(), pitchers(), 'categories', min_pa=100, min_ip=50)
    assert 'D' not in ranked['Name'].tolist()
    assert ranked.index.name == 'rank' and ranked.index[0] == 1
    assert ranked['fantasy_score'].is_monotonic_decreasing
    assert set(ranked['player_type']) == {'batter', 'pitcher'}


def test_rank_does_not_mutate_inputs():
    b = batters()
    scoring.rank(b, pitchers(), 'points')
    assert 'fantasy_score' not in b.columns


def test_invalid_scoring_type():
    with pytest.raises(ValueError):
        scoring.score_batters(batters(), 'h2h')


class StubData:
    def batting(self, season):
        return batters()

    def pitching(self, season):
        return pitchers()

    def projections(self, kind, system):
        return batters() if kind == 'bat' else pitchers()


def test_loaders_use_injected_data():
    assert len(scoring.season_rankings(2025, 'roto', StubData(), min_pa=0, min_ip=0)) == 7
    assert len(scoring.projection_rankings('atc', 'points', StubData())) == 6  # D under 100 PA
