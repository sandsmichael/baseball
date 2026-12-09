import pandas as pd
import pytest

from api.serializers import col, table
from api.stat_scales import scale_table


def test_ties_missing_identity_and_no_mutation():
    pool = pd.DataFrame({'HR': [0, 10, 10, 20, None, float('inf')]})
    raw = table(pd.DataFrame({'HR': [10, None], 'Age': [25, 26], 'Season': [2025, 2026]}), [col('HR'), col('Age'), col('Season')])
    result = scale_table(raw, pool, 'percentile')
    assert result['rows'][0] == {'HR': 50, 'Age': 25, 'Season': 2025}
    assert result['rows'][1]['HR'] is None
    assert raw['rows'][0]['HR'] == 10
    assert result['columns'][0]['format'] == 'dec1'


def test_population_zscores_and_degenerate_pools():
    raw = table(pd.DataFrame({'ERA': [1, 2, 3, None]}), [col('ERA')])
    result = scale_table(raw, pd.DataFrame({'ERA': [1, 2, 3]}), 'zscore')
    assert result['rows'][0]['ERA'] == pytest.approx(-1.224744871)
    assert result['rows'][2]['ERA'] == pytest.approx(1.224744871)
    assert scale_table(raw, pd.DataFrame({'ERA': [2, 2]}), 'zscore')['rows'][1]['ERA'] == 0
    assert scale_table(raw, pd.DataFrame(), 'percentile')['rows'][0]['ERA'] is None
