"""Draft prep: rankings from stats or projections, Yahoo ADP comparison, category targets.

    from bball.fantasy import draft
    board = draft.draft_rankings('roto', system='atc')        # projection-based
    value = draft.draft_value(Yahoo(season=2026).adp(300), board)
    draft.power_speed_targets(data.projections('bat', 'atc'))
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

from .names import is_pitcher, norm_name
from .scoring import pitcher_role, rank, resolve_data

if TYPE_CHECKING:
    from bball.data import BaseballData

TARGET_COLUMNS = ['IDfg', 'mlbam_id', 'Name', 'Team', 'G', 'PA', 'HR', 'R', 'RBI', 'SB', 'AVG']
VALUE_COLUMNS = ['name', 'team', 'player_type', 'positions', 'adp', 'adp_rank',
                 'fantasy_rank', 'fantasy_score', 'value']


def _with_positions(batting: pd.DataFrame, pitching: pd.DataFrame,
                    positions: pd.Series | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Set ``Pos``: batters from an IDfg → position map (FanGraphs ``minpos``), pitchers SP/RP."""
    batting, pitching = batting.copy(), pitching.copy()
    if 'minpos' in batting.columns:
        batting['Pos'] = batting['minpos']
    elif positions is not None:
        batting['Pos'] = batting['IDfg'].map(positions)
    pitching['Pos'] = pitcher_role(pitching)
    return batting, pitching


def draft_rankings(scoring_type: str, system: str | None = None, season: int | None = None,
                   data: BaseballData | None = None, min_pa: float = 100,
                   min_ip: float = 20) -> pd.DataFrame:
    """Ranked player pool for the draft.

    ``system`` given → FanGraphs projections for that system; otherwise the FanGraphs
    leaderboards for ``season`` (default: last completed season, ``CURRENT_SEASON - 1``).
    Output is :func:`bball.fantasy.scoring.rank` plus a ``Pos`` column.
    """
    d = resolve_data(data)
    if system:
        batting, pitching = d.projections('bat', system), d.projections('pit', system)
        positions = None
    else:
        if season is None:
            from bball.config import CURRENT_SEASON
            season = CURRENT_SEASON - 1
        batting, pitching = d.batting(season), d.pitching(season)
        batting = batting.drop(columns=['Pos'], errors='ignore')  # FanGraphs 'Pos' is the WAR adjustment
        proj = d.projections('bat', 'steamer')
        positions = proj.drop_duplicates('IDfg').set_index('IDfg')['minpos'] if 'minpos' in proj.columns else None
    batting, pitching = _with_positions(batting, pitching, positions)
    return rank(batting, pitching, scoring_type, min_pa, min_ip)


def draft_value(adp: pd.DataFrame, rankings: pd.DataFrame) -> pd.DataFrame:
    """Compare Yahoo ADP with a ranking to find under/over-valued players.

    Args:
        adp:      :meth:`Yahoo.adp` output (name, team, positions, adp; index = ADP rank).
        rankings: :func:`scoring.rank` output (Name, fantasy_score, player_type; index = rank).

    Players are matched on normalized name + batter/pitcher, so Ohtani's two Yahoo
    entries pair with the right rows. ``value = adp_rank - fantasy_rank``: positive means
    he is drafted later than the ranking says he should be.

    Returns VALUE_COLUMNS sorted by value desc, index ``rank`` from 1.
    """
    a = adp.rename_axis('adp_rank').reset_index()
    a['_key'] = a['name'].map(norm_name)
    a['player_type'] = a['positions'].map(lambda p: 'pitcher' if is_pitcher(p) else 'batter')
    r = rankings.rename_axis('fantasy_rank').reset_index()[['fantasy_rank', 'Name', 'fantasy_score', 'player_type']]
    r['_key'] = r['Name'].map(norm_name)
    r = r.drop_duplicates(['_key', 'player_type'])

    out = a.merge(r, on=['_key', 'player_type'])
    out['value'] = out['adp_rank'] - out['fantasy_rank']
    out = out.reindex(columns=VALUE_COLUMNS).sort_values('value', ascending=False, kind='stable').reset_index(drop=True)
    out.index = pd.RangeIndex(1, len(out) + 1, name='rank')
    return out


def _targets(batting: pd.DataFrame, mask: pd.Series, sort: list[str]) -> pd.DataFrame:
    cols = [c for c in TARGET_COLUMNS if c in batting.columns]
    return (batting.loc[mask, cols].sort_values(sort, ascending=False)
            .round({'HR': 1, 'R': 1, 'RBI': 1, 'SB': 1, 'AVG': 3}).reset_index(drop=True))


def power_speed_targets(batting: pd.DataFrame, hr: float = 20, sb: float = 20) -> pd.DataFrame:
    """Batters at or above ``hr`` HR and ``sb`` SB (e.g. the 20/20 or 30/30 club), by HR then SB."""
    return _targets(batting, (batting['HR'] >= hr) & (batting['SB'] >= sb), ['HR', 'SB'])


def average_targets(batting: pd.DataFrame, min_avg: float = 0.295, min_pa: float = 300) -> pd.DataFrame:
    """Batters with AVG ≥ ``min_avg`` over at least ``min_pa`` PA, highest first."""
    return _targets(batting, (batting['AVG'] >= min_avg) & (batting['PA'] >= min_pa), ['AVG'])
