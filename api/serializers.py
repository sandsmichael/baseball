"""DataFrame → JSON: NaN/inf → null, numpy → native, timestamps → ISO strings.

Table endpoints share one shape: ``{columns: [{key, label, format}], rows: [...]}``
where ``format`` is one of ``int | rate | pct | dec1 | dec2 | str``.
"""
import math
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

FORMATS = ('int', 'rate', 'pct', 'dec1', 'dec2', 'str')

RATE_STATS = {'AVG', 'OBP', 'SLG', 'OPS', 'ISO', 'BABIP', 'wOBA', 'xwOBA', 'xAVG', 'xSLG', 'pct',
              'ba', 'est_ba', 'slg', 'est_slg', 'woba', 'est_woba', 'est_ba_minus_ba_diff',
              'est_slg_minus_slg_diff', 'est_woba_minus_woba_diff'}
DEC2_STATS = {'ERA', 'WHIP', 'FIP', 'xFIP', 'SIERA', 'xERA', 'tERA', 'kwERA', 'K/9', 'BB/9', 'HR/9', 'H/9',
              'K/BB', 'BB/K', 'GB/FB', 'RS/9', 'E-F', 'era', 'xera', 'era_minus_xera_diff', 'fantasy_score',
              'WPA', 'RE24', 'Clutch'}
INT_STATS = {'G', 'GS', 'PA', 'AB', 'H', '1B', '2B', '3B', 'HR', 'R', 'RBI', 'BB', 'IBB', 'SO', 'HBP', 'SF', 'SH',
             'GDP', 'SB', 'CS', 'W', 'L', 'SV', 'HLD', 'BS', 'CG', 'ShO', 'QS', 'TBF', 'ER', 'Age', 'Season',
             'Events', 'Barrels', 'HardHit', 'rank', 'adp_rank', 'fantasy_rank', 'value', 'pa', 'bip', 'barrels',
             'IDfg', 'mlbam_id', 'division_rank', 'RS', 'RA', 'run_diff', 'swords', 'Outs'}
STR_STATS = {'Name', 'Team', 'Pos', 'minpos', 'player_type', 'team', 'position', 'abbrev', 'league', 'division',
             'GB', 'WCGB', 'clinched', 'name', 'positions', 'Bats', 'Throws'}


def infer_format(key: str) -> str:
    if key in STR_STATS:
        return 'str'
    if key in INT_STATS:
        return 'int'
    if key in RATE_STATS:
        return 'rate'
    if key in DEC2_STATS or key.startswith(('z_', 'pts_')):
        return 'dec2'
    if key.endswith('%'):
        return 'pct'
    return 'dec1'


def col(key: str, label: str | None = None, fmt: str | None = None) -> dict:
    """Column metadata ``{key, label, format}``."""
    return {'key': key, 'label': label or key, 'format': fmt or infer_format(key)}


def clean(v: Any) -> Any:
    """One scalar → JSON-safe Python value."""
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return v.isoformat()
    if isinstance(v, np.ndarray):
        return [clean(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    return v


def records(df: pd.DataFrame | None, columns: list[str] | None = None, index: str | None = None,
            digits: int | None = None) -> list[dict]:
    """DataFrame → list of JSON-safe dicts.

    ``columns`` restricts (and orders) output to those present. A named index is kept as
    a column unless it is an unnamed RangeIndex; ``index`` renames it. ``digits`` rounds floats.
    """
    if df is None or df.empty:
        return []
    if index or df.index.name:
        df = df.rename_axis(index or df.index.name).reset_index()
    if columns is not None:
        df = df[[c for c in dict.fromkeys(columns) if c in df.columns]]
    if digits is not None:
        df = df.round(digits)
    return [{str(k): clean(v) for k, v in row.items()} for row in df.to_dict(orient='records')]


def series_dict(s: pd.Series | dict | None) -> dict:
    if s is None:
        return {}
    return {str(k): clean(v) for k, v in dict(s).items()}


def table(df: pd.DataFrame | None, columns: list[dict], extra: list[str] = (), **meta) -> dict:
    """Shared table response: ``{columns, rows, **meta}``.

    ``columns`` is column metadata (see :func:`col`); only columns present in ``df`` are
    returned. ``extra`` keys (ids etc.) are included in rows but not listed in ``columns``.
    """
    if df is not None and df.index.name:
        df = df.reset_index()
    present = set(df.columns) if df is not None else set()
    cols = [c for c in columns if c['key'] in present]
    keys = [*extra, *(c['key'] for c in cols)]
    return {'columns': cols, 'rows': records(df, keys, digits=4), **meta}
