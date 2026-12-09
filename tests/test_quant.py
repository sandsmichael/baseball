"""Deterministic checks for event definitions, temporal leakage and analog selection."""
import numpy as np
import pandas as pd
import pytest

from bball.research.quant import SimilarityModel, prepare_history, run_study, training_pairs


@pytest.fixture
def history_frames():
    rng = np.random.default_rng(42)
    frames = {}
    for year in range(2010, 2018):
        n = 60
        frames[year] = pd.DataFrame({
            'IDfg': range(1, n + 1), 'Name': [f'Player {i}' for i in range(1, n + 1)], 'Team': 'TST',
            'Age': rng.integers(22, 35, n), 'PA': rng.integers(250, 700, n),
            'WAR': (np.arange(n) + year) % 6 - .5,
            'wRC+': rng.normal(110, 20, n), 'ISO': rng.normal(.18, .03, n),
            'BABIP': rng.normal(.30, .02, n), 'BB%': rng.normal(.09, .01, n),
            'K%': rng.normal(.22, .02, n), 'AVG': rng.normal(.26, .02, n),
            'OBP': rng.normal(.33, .02, n), 'SLG': rng.normal(.44, .03, n), 'SB': rng.integers(0, 30, n),
        })
    return frames


def test_event_definitions_and_missing_outcomes(history_frames):
    history_frames[2010].loc[:2, 'WAR'] = [1, 3, 2]
    history_frames[2011].loc[:2, 'WAR'] = [4, 1, 3]
    history_frames[2011].loc[3, 'PA'] = 10
    history = prepare_history(history_frames, 'bat')
    breakout = training_pairs(history, 'breakout', 2011).set_index('IDfg')
    regression = training_pairs(history, 'regression', 2011).set_index('IDfg')
    assert breakout.loc[1, 'event']
    assert not breakout.loc[3, 'event']  # Reaches 3, but gains only 1.
    assert regression.loc[2, 'event']
    assert 4 not in breakout.index and 4 not in regression.index
    assert breakout.outcome_season.max() == 2011


def test_future_outcomes_cannot_change_predictions(history_frames):
    expected = run_study(history_frames, 'breakout', 'bat', 2016, 2016, 10)
    history_frames[2017]['WAR'] = 999
    actual = run_study(history_frames, 'breakout', 'bat', 2016, 2016, 10)
    assert actual == expected
    assert actual['training_outcome_through'] <= 2016
    for fold in actual['validation']:
        assert fold['training_outcome_through'] < fold['outcome_season']
    for candidate in actual['rows']:
        assert 0 <= candidate['score'] <= 1
        assert candidate['neighbors'] == 10
        assert all(a['IDfg'] != candidate['IDfg'] for a in candidate['analogs'])
        assert all(a['Season'] + 1 <= 2016 for a in candidate['analogs'])


def test_preprocessing_is_fit_only_on_training(history_frames):
    history = prepare_history(history_frames, 'bat')
    train = training_pairs(history, 'breakout', 2015)
    model = SimilarityModel(train, 'bat', 10)
    medians = model.medians.copy()
    scales = model.scales.copy()
    row = history.iloc[0].copy()
    row['PA'] = 10000
    row['AVG'] = np.nan
    result = model.predict(row)
    assert 'AVG' in result['imputed_features']
    np.testing.assert_array_equal(model.medians, medians)
    np.testing.assert_array_equal(model.scales, scales)


def test_short_season_and_provisional_training_are_excluded(history_frames):
    history_frames[2020] = history_frames[2010].copy()
    history_frames[2021] = history_frames[2011].copy()
    result = run_study(history_frames, 'regression', 'bat', 2021, 2016, 20)
    assert result['provisional']
    assert result['training_outcome_through'] <= 2016
    assert 2020 not in prepare_history(history_frames, 'bat').Season.unique()
    assert all(a['Season'] != 2020 for r in result['rows'] for a in r['analogs'])


def test_insufficient_history_is_explicit(history_frames):
    result = run_study({2010: history_frames[2010]}, 'breakout', 'bat', 2010, 2010)
    assert result['status'] == 'insufficient_history'
    assert result['rows'] == [] and result['base_rate'] is None
