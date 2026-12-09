"""Shared percentile and z-score values for hitters and pitchers."""
import numpy as np
import pandas as pd

from .scoring import YAHOO_SCORING, ip_to_outs, zscore

CATEGORIES = ['R', 'HR', 'RBI', 'SB', 'AVG']
VALUE_COLUMNS = ['h2h_value', 'roto_value', 'points_value', 'projected_points',
                 *(f'percentile_{c}' for c in CATEGORIES), 'percentile_AVG_impact',
                 *(f'points_percentile_{c}' for c in YAHOO_SCORING['points']['batting']),
                 'h2h_rank', 'roto_rank', 'points_rank']


def percentile(values: pd.Series) -> pd.Series:
    """0–100 midrank percentiles; ties share a rank, singleton/all-equal pools get 50."""
    if len(values) < 2:
        return pd.Series(50.0, index=values.index)
    return (values.rank(method='average') - 1) / (len(values) - 1) * 100


def value_hitters(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """H2H/roto average category percentiles; points ranks the app's weighted points total.

    H2H uses raw AVG; roto uses excess hits over the AB-weighted pool average.
    These are projection comparison heuristics, not matchup win probabilities.
    Each scoring pool requires all its inputs; missing values are never treated as zero.
    """
    df = frame.copy().reset_index(drop=True)
    for key in [*VALUE_COLUMNS, 'h2h_zscore', 'roto_zscore', 'points_zscore',
                *(f'z_{c}' for c in [*CATEGORIES, 'AVG_impact']),
                *(f'points_z_{c}' for c in YAHOO_SCORING['points']['batting'])]:
        df[key] = np.nan
    weights = YAHOO_SCORING['points']['batting']
    required = list(dict.fromkeys(['PA', 'AB', *CATEGORIES, *weights]))
    values = df.reindex(columns=required).apply(pd.to_numeric, errors='coerce')
    # Some providers report hits rather than singles.
    if '1B' not in frame.columns and {'H', '2B', '3B', 'HR'} <= set(frame.columns):
        hits = pd.to_numeric(df['H'], errors='coerce')
        values['1B'] = hits - values[['2B', '3B', 'HR']].sum(axis=1, min_count=3)
    meta = {'category_players': 0, 'points_players': 0, 'points_weights': weights}
    category_cols = ['PA', 'AB', *CATEGORIES]
    valid = np.isfinite(values[category_cols]).all(axis=1) & (values[category_cols] >= 0).all(axis=1)
    valid &= (values['PA'] > 0) & (values['AB'] > 0) & (values['AVG'] <= 1)
    pool = values.loc[valid]
    meta['category_players'] = len(pool)
    if not pool.empty:
        for cat in CATEGORIES:
            df.loc[pool.index, f'percentile_{cat}'] = percentile(pool[cat])
        for cat in CATEGORIES:
            df.loc[pool.index, f'z_{cat}'] = zscore(pool[cat])
        avg = (pool['AVG'] * pool['AB']).sum() / pool['AB'].sum()
        df.loc[pool.index, 'percentile_AVG_impact'] = percentile((pool['AVG'] - avg) * pool['AB'])
        df.loc[pool.index, 'z_AVG_impact'] = zscore((pool['AVG'] - avg) * pool['AB'])
        df.loc[pool.index, 'h2h_zscore'] = df.loc[pool.index, [f'z_{c}' for c in CATEGORIES]].sum(axis=1)
        df.loc[pool.index, 'roto_zscore'] = df.loc[pool.index, [*[f'z_{c}' for c in CATEGORIES[:-1]], 'z_AVG_impact']].sum(axis=1)
        counting = [f'percentile_{cat}' for cat in CATEGORIES[:-1]]
        df.loc[pool.index, 'h2h_value'] = df.loc[pool.index, [*counting, 'percentile_AVG']].mean(axis=1)
        df.loc[pool.index, 'roto_value'] = df.loc[pool.index, [*counting, 'percentile_AVG_impact']].mean(axis=1)
    point_cols = ['PA', *weights]
    valid_points = np.isfinite(values[point_cols]).all(axis=1) & (values[point_cols] >= 0).all(axis=1)
    valid_points &= values['PA'] > 0
    point_pool = values.loc[valid_points]
    meta['points_players'] = len(point_pool)
    if not point_pool.empty:
        for stat in weights:
            df.loc[point_pool.index, f'points_percentile_{stat}'] = percentile(point_pool[stat])
            df.loc[point_pool.index, f'points_z_{stat}'] = zscore(point_pool[stat])
        totals = sum(point_pool[stat] * weight for stat, weight in weights.items())
        df.loc[point_pool.index, 'projected_points'] = totals
        df.loc[point_pool.index, 'points_value'] = percentile(totals)
        df.loc[point_pool.index, 'points_zscore'] = zscore(totals)
    for scoring in ('h2h', 'roto', 'points'):
        df[f'{scoring}_z_rank'] = df[f'{scoring}_zscore'].rank(ascending=False, method='min')
        df[f'{scoring}_rank'] = df[f'{scoring}_value'].rank(ascending=False, method='min')
    return df, meta


def value_pitchers(frame: pd.DataFrame, *, actual: bool = False) -> tuple[pd.DataFrame, dict]:
    """Higher is better; roto rate impact is weighted by innings.

    Actual IP uses baseball outs notation; fractional projection IP stays fractional.
    Missing inputs exclude a player only from the affected scoring pool.
    """
    df = frame.copy().reset_index(drop=True)
    cats = ['W', 'SV', 'SO', 'ERA', 'WHIP']
    weights = YAHOO_SCORING['points']['pitching']
    components = [*cats, 'ERA_impact', 'WHIP_impact']
    for key in [*(f'{s}_{suffix}' for s in ('h2h', 'roto', 'points')
                  for suffix in ('value', 'rank', 'zscore', 'z_rank')),
                'projected_points', *(f'{prefix}_{c}' for prefix in ('percentile', 'z') for c in components),
                *(f'{prefix}_{c}' for prefix in ('points_percentile', 'points_z') for c in weights)]:
        df[key] = np.nan
    values = df.reindex(columns=list(dict.fromkeys(['IP', *cats, *weights]))).apply(pd.to_numeric, errors='coerce')
    innings = values['IP']
    if actual:
        innings = ip_to_outs(innings.where(np.isfinite(innings))) / 3
        innings = innings.where(np.isfinite(values['IP']))
    values['IP'] = innings
    if 'Outs' not in frame.columns:
        values['Outs'] = innings * 3
    valid = np.isfinite(values[['IP', *cats]]).all(axis=1) & (values[['IP', *cats]] >= 0).all(axis=1) & (innings > 0)
    pool = values.loc[valid]
    meta = {'category_players': len(pool), 'points_players': 0, 'points_weights': weights}
    if not pool.empty:
        raw = pool[cats].copy()
        for cat in ('ERA', 'WHIP'):
            raw[cat] = -pool[cat]
            mean = (pool[cat] * pool.IP).sum() / pool.IP.sum()
            raw[f'{cat}_impact'] = (mean - pool[cat]) * pool.IP
        for cat in components:
            df.loc[pool.index, f'percentile_{cat}'] = percentile(raw[cat])
            df.loc[pool.index, f'z_{cat}'] = zscore(raw[cat])
        for scoring, columns in [('h2h', cats), ('roto', ['W', 'SV', 'SO', 'ERA_impact', 'WHIP_impact'])]:
            df.loc[pool.index, f'{scoring}_value'] = df.loc[pool.index, [f'percentile_{c}' for c in columns]].mean(axis=1)
            df.loc[pool.index, f'{scoring}_zscore'] = df.loc[pool.index, [f'z_{c}' for c in columns]].sum(axis=1)
    valid = np.isfinite(values[['IP', *weights]]).all(axis=1) & (values[['IP', *weights]] >= 0).all(axis=1) & (innings > 0)
    pool = values.loc[valid]
    meta['points_players'] = len(pool)
    if not pool.empty:
        totals = sum(pool[c] * w for c, w in weights.items())
        df.loc[pool.index, 'projected_points'] = totals
        df.loc[pool.index, 'points_value'] = percentile(totals)
        df.loc[pool.index, 'points_zscore'] = zscore(totals)
        for cat, weight in weights.items():
            favorable = pool[cat] * (1 if weight > 0 else -1)
            df.loc[pool.index, f'points_percentile_{cat}'] = percentile(favorable)
            df.loc[pool.index, f'points_z_{cat}'] = zscore(favorable)
    for scoring in ('h2h', 'roto', 'points'):
        df[f'{scoring}_rank'] = df[f'{scoring}_value'].rank(ascending=False, method='min')
        df[f'{scoring}_z_rank'] = df[f'{scoring}_zscore'].rank(ascending=False, method='min')
    return df, meta
