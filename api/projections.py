"""Shared projection sources and table metadata for research and fantasy."""
from typing import Literal

import pandas as pd
from fastapi import HTTPException

from bball import config
from bball.fantasy.scoring import PROJECTION_SYSTEMS
from bball.fantasy.valuation import value_hitters, value_pitchers
from bball.retrievers import fangraphs
from .deps import get_data
from .serializers import col, table
from .stat_scales import Scale, scale_table

PLAYER_ID_COLS = ['IDfg', 'mlbam_id']
LABELS = {
    'BaseRunning': 'BsR', 'Offense': 'Off', 'Defense': 'Def', 'Fielding': 'Fld', 'Positional': 'Pos',
    'wLeague': 'Lg', 'Replacement': 'Rep', 'Dollars': '$', 'Batting': 'Bat', 'maxEV': 'maxEV',
    'AvgBatSpeed': 'Bat Speed', 'sp_stuff': 'Stuff+', 'sp_location': 'Location+', 'sp_pitching': 'Pitching+',
    'FBv': 'FBv', 'RA9-Wins': 'RA9-W', 'LOB-Wins': 'LOB-W', 'BIP-Wins': 'BIP-W',
}


def projection_table(kind: Literal['bat', 'pit'] = 'bat', system: str = 'atc', season: int | None = None, scale: Scale = 'raw', *, fantasy: bool = False, limit: int | None = 500):
    """Projected or actual stats, sorted by WAR (or PA/IP); limit=None includes every player."""
    if system not in PROJECTION_SYSTEMS:
        raise HTTPException(422, f'system must be one of {PROJECTION_SYSTEMS}')
    refreshing = False
    if season is not None:
        if not fangraphs.FIRST_SEASON <= season <= config.CURRENT_SEASON:
            raise HTTPException(422, f'season must be between {fangraphs.FIRST_SEASON} and {config.CURRENT_SEASON}')
        df, refreshing = get_data().season_snapshot('batting' if kind == 'bat' else 'pitching', season)
    else:
        df = get_data().projections(kind, system)
    # Select the shared leaderboard pool before computing any fantasy percentiles.
    key = next((c for c in ('WAR', 'PA', 'IP') if c in df.columns), None)
    df = df.sort_values(key, ascending=False, kind='stable') if key and not df.empty else df
    if limit is not None:
        df = df.head(limit)
    valuation = None
    if fantasy:
        df, valuation = value_hitters(df) if kind == 'bat' else value_pitchers(df, actual=season is not None)
    # Provider feeds can roll over independently; never infer their year from today's date.
    season_key = next((k for k in ('Season', 'season', 'Year', 'year') if k in df.columns), None)
    seasons = sorted({int(v) for v in pd.to_numeric(df[season_key], errors='coerce').dropna()}) if season_key else []
    if not seasons and df.attrs.get('projection_season') is not None:
        seasons = [int(df.attrs['projection_season'])]
    if season is not None:
        seasons = [season]
    internal = {*PLAYER_ID_COLS, 'playerid', 'playerids', 'teamid', 'playerTeamId',
                'UPURL', 'ShortName', 'positionDB'}
    keys = [k for k in df.columns if k not in internal]
    columns = []
    for key in keys:
        fmt = None
        if key in ('minpos', 'League') or not pd.api.types.is_numeric_dtype(df[key]):
            fmt = 'str'
        elif season is None and key not in ('Season', 'season', 'Year', 'year', 'Age') and col(key)['format'] == 'int':
            fmt = 'dec1'  # Expected counts are fractional, unlike actual season totals.
        value_labels = {'h2h_value': 'H2H value', 'roto_value': 'Roto value',
                        'points_value': 'Points value', 'projected_points': 'Projected points',
                        **{f'percentile_{c}': f'{c} percentile' for c in ('R', 'HR', 'RBI', 'SB', 'AVG')},
                        'percentile_AVG_impact': 'AVG impact percentile'}
        if key in value_labels:
            fmt = 'dec1'
        if key.startswith('points_percentile_'):
            value_labels[key] = f'Points {key.removeprefix("points_percentile_")} percentile'
            fmt = 'dec1'
        rank_labels = {'h2h_rank': 'H2H rank', 'roto_rank': 'Roto rank', 'points_rank': 'Points rank'}
        if key in rank_labels:
            value_labels.update(rank_labels)
            fmt = 'int'
        if season is not None:
            value_labels['projected_points'] = 'Points total'
        if key.endswith('_zscore'):
            value_labels[key] = f'{key.split("_")[0].upper()} z-score'
            fmt = 'dec2'
        elif key.endswith('_z_rank'):
            value_labels[key] = f'{key.split("_")[0].upper()} z-rank'
            fmt = 'int'
        elif key.startswith(('z_', 'points_z_', 'percentile_')):
            value_labels[key] = key.replace('points_z_', 'Points z ').replace('z_', 'z ').replace('percentile_', 'Percentile ').replace('_', ' ')
            fmt = 'dec2'
        columns.append(col(key, value_labels.get(key, 'Position' if key == 'minpos' else LABELS.get(key)), fmt))
    return scale_table(table(df, columns, PLAYER_ID_COLS, kind=kind, system=system, seasons=seasons, valuation=valuation,
                 source='actual' if season is not None else 'projections', refreshing=refreshing), df, scale)

