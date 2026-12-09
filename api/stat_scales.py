"""Stat display scales, calculated against complete eligible populations."""
from typing import Literal

import numpy as np
import pandas as pd

Scale = Literal['raw', 'percentile', 'zscore']
IDENTITY = {'Season', 'season', 'Year', 'year', 'Age', 'IDfg', 'mlbam_id'}


def scale_table(result: dict, population: pd.DataFrame, scale: Scale) -> dict:
    if scale == 'raw':
        return result
    result = {**result, 'columns': [dict(c) for c in result['columns']],
              'rows': [dict(r) for r in result['rows']]}
    for c in result['columns']:
        key = c['key']
        if c['format'] == 'str' or key in IDENTITY or key.startswith(('percentile_', 'points_percentile_', 'z_', 'points_z_')) or key.endswith(('_rank', '_value', '_zscore')):
            continue
        c['scale'] = scale
        c['format'] = 'dec1' if scale == 'percentile' else 'dec2'
        c['label'] = f"{c.get('label', key)} {'%ile' if scale == 'percentile' else 'z'}"
        values = pd.to_numeric(population[key], errors='coerce') if key in population else pd.Series(dtype=float)
        values = values[np.isfinite(values)].to_numpy(dtype=float)
        values = np.sort(values)
        mean = values.mean() if len(values) else 0
        std = values.std(ddof=0) if len(values) else 0
        for row in result['rows']:
            value = row.get(key)
            if not isinstance(value, (int, float)) or not np.isfinite(value) or not len(values):
                row[key] = None
            elif scale == 'percentile':
                # Mid-distribution rank: tied observations share the midpoint.
                row[key] = float(50 * (np.searchsorted(values, value, side='left') + np.searchsorted(values, value, side='right')) / len(values))
            else:
                row[key] = float((value - mean) / std) if std > 0 else (0.0 if value == values[0] else None)
    return result
