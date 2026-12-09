"""Fantasy scoring: Yahoo-standard 5x5 z-scores (categories / roto) and points.

All scoring functions are pure: they take FanGraphs-shaped batting / pitching frames
(historical leaderboards or projections) and return copies with per-stat columns
(``z_*`` or ``pts_*``), ``fantasy_score`` and ``player_type`` added.

    from bball.fantasy.scoring import rank, season_rankings
    rank(batting_df, pitching_df, 'roto')          # pure
    season_rankings(2025, 'points')                # loads via BaseballData
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from bball.data import BaseballData

PROJECTION_SYSTEMS = [
    'steamer',    # Steamer full-season
    'steamerr',   # Steamer rest-of-season
    'zips',       # ZiPS full-season
    'zipr',       # ZiPS rest-of-season
    'atc',        # ATC
    'thebat',     # The BAT
    'thebatx',    # The BAT X
    'fangraphs',  # Depth Charts (Steamer/ZiPS blend with playing time)
]
PRESEASON_ONLY_SYSTEMS = {'fangraphs', 'zipr'}  # FanGraphs returns 500 once the season is over

SCORING_TYPES = ('categories', 'roto', 'points')

YAHOO_SCORING = {
    'categories': {
        'batting': ['R', 'HR', 'RBI', 'SB', 'AVG'],
        'pitching': ['W', 'SV', 'SO', 'ERA', 'WHIP'],
    },
    'roto': {
        'batting': ['R', 'HR', 'RBI', 'SB', 'AVG'],
        'pitching': ['W', 'SV', 'SO', 'ERA', 'WHIP'],
    },
    'points': {
        'batting': {
            '1B': 2.6, '2B': 5.2, '3B': 7.8, 'HR': 10.4,
            'R': 1.9, 'RBI': 1.9, 'BB': 2.6, 'SB': 4.2, 'HBP': 2.6,
        },
        'pitching': {
            'W': 8.0, 'SV': 8.0, 'SO': 3.0, 'Outs': 1.0,
            'H': -1.3, 'BB': -1.3, 'HBP': -1.3, 'ER': -3.0,
        },
    },
}


def _check(scoring_type: str) -> None:
    if scoring_type not in SCORING_TYPES:
        raise ValueError(f'scoring_type must be one of {SCORING_TYPES}, got {scoring_type!r}')


def zscore(s: pd.Series) -> pd.Series:
    """Standard score; all zeros when the series has no spread."""
    std = s.std()
    if not std or pd.isna(std):
        return pd.Series(0.0, index=s.index)
    return (s - s.mean()) / std


def ip_to_outs(ip: pd.Series) -> pd.Series:
    """Innings → outs. Handles FanGraphs notation (195.1 = 195⅓) and true decimals (195.333)."""
    ip = pd.to_numeric(ip, errors='coerce').fillna(0.0)
    whole = np.floor(ip)
    frac = (ip - whole).round(4)
    notation = frac.isin([0.1, 0.2])
    thirds = np.where(notation, frac * 10, frac * 3).round()
    return (whole * 3 + thirds).astype(int)


def pitcher_role(pitching: pd.DataFrame) -> pd.Series:
    """'SP' if GS/G ≥ 0.5 else 'RP'."""
    return pd.Series(np.where(pitching['GS'] / pitching['G'].clip(lower=1) >= 0.5, 'SP', 'RP'),
                     index=pitching.index)


def _col(df: pd.DataFrame, stat: str) -> pd.Series:
    return df[stat].fillna(0) if stat in df.columns else pd.Series(0.0, index=df.index)


def score_batters(batting: pd.DataFrame, scoring_type: str) -> pd.DataFrame:
    """Add ``z_*`` (categories/roto) or ``pts_*`` (points) columns and ``fantasy_score``.

    AVG is scored as excess hits over the pool mean, ``(AVG - mean) * AB``, so
    playing time matters. Z-scores are relative to the frame passed in.
    """
    _check(scoring_type)
    df = batting.copy()
    cfg = YAHOO_SCORING[scoring_type]['batting']
    if scoring_type == 'points':
        parts = {f'pts_{s}': _col(df, s) * w for s, w in cfg.items()}
    else:
        parts = {}
        for cat in cfg:
            if cat == 'AVG':
                parts['z_AVG'] = zscore((df['AVG'] - df['AVG'].mean()) * df['AB'])
            else:
                parts[f'z_{cat}'] = zscore(_col(df, cat))
    df = df.assign(**parts)
    df['fantasy_score'] = sum(parts.values())
    df['player_type'] = 'batter'
    return df


def score_pitchers(pitching: pd.DataFrame, scoring_type: str) -> pd.DataFrame:
    """Add ``z_*`` / ``pts_*`` columns and ``fantasy_score``.

    ERA is scored as runs saved vs the pool mean, ``(mean - ERA) * IP / 9``; WHIP as
    baserunners saved, ``(mean - WHIP) * IP``. Points use ``Outs`` derived from IP.
    """
    _check(scoring_type)
    df = pitching.copy()
    cfg = YAHOO_SCORING[scoring_type]['pitching']
    if scoring_type == 'points':
        df['Outs'] = ip_to_outs(df['IP'])
        parts = {f'pts_{s}': _col(df, s) * w for s, w in cfg.items()}
    else:
        parts = {}
        for cat in cfg:
            if cat == 'ERA':
                parts['z_ERA'] = zscore((df['ERA'].mean() - df['ERA']) * df['IP'] / 9)
            elif cat == 'WHIP':
                parts['z_WHIP'] = zscore((df['WHIP'].mean() - df['WHIP']) * df['IP'])
            else:
                parts[f'z_{cat}'] = zscore(_col(df, cat))
    df = df.assign(**parts)
    df['fantasy_score'] = sum(parts.values())
    df['player_type'] = 'pitcher'
    return df


def rank(batting: pd.DataFrame, pitching: pd.DataFrame, scoring_type: str,
         min_pa: float = 100, min_ip: float = 20) -> pd.DataFrame:
    """Score qualified batters (PA ≥ ``min_pa``) and pitchers (IP ≥ ``min_ip``) and rank them together.

    Returns all input columns plus ``z_*``/``pts_*``, ``fantasy_score`` and ``player_type``
    ('batter'|'pitcher'), sorted by ``fantasy_score`` desc with a 1-based ``rank`` index.
    """
    bat = score_batters(batting[batting['PA'] >= min_pa], scoring_type)
    pit = score_pitchers(pitching[pitching['IP'] >= min_ip], scoring_type)
    out = (pd.concat([bat, pit], ignore_index=True)
           .sort_values('fantasy_score', ascending=False, kind='stable')
           .reset_index(drop=True))
    out.index = pd.RangeIndex(1, len(out) + 1, name='rank')
    return out


# ── Loaders (BaseballData) ────────────────────────────────────────────────────

def resolve_data(data: BaseballData | None) -> BaseballData:
    """``data`` or a default :class:`~bball.data.BaseballData`."""
    if data is not None:
        return data
    from bball.data import BaseballData
    return BaseballData()


def season_rankings(season: int, scoring_type: str, data: BaseballData | None = None,
                    min_pa: float = 100, min_ip: float = 20) -> pd.DataFrame:
    """:func:`rank` on a season's FanGraphs batting + pitching leaderboards."""
    d = resolve_data(data)
    return rank(d.batting(season), d.pitching(season), scoring_type, min_pa, min_ip)


def projection_rankings(system: str, scoring_type: str, data: BaseballData | None = None,
                        min_pa: float = 100, min_ip: float = 20) -> pd.DataFrame:
    """:func:`rank` on FanGraphs projections for ``system`` (see PROJECTION_SYSTEMS)."""
    d = resolve_data(data)
    return rank(d.projections('bat', system), d.projections('pit', system), scoring_type, min_pa, min_ip)
