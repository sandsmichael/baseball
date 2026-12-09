"""Match Yahoo players (names only) to FanGraphs stats and projections.

Yahoo gives no FanGraphs/MLBAM ids, so the join is on :func:`norm_name`, falling back
to a prefix match on the first six normalized characters.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pandas as pd

from .names import norm_name
from .scoring import PRESEASON_ONLY_SYSTEMS, PROJECTION_SYSTEMS, resolve_data

if TYPE_CHECKING:
    from bball.data import BaseballData

BAT_STAT_COLUMNS = ['G', 'PA', 'AB', 'H', 'HR', 'RBI', 'R', 'SB', 'AVG', 'OBP', 'SLG', 'OPS',
                    'wRC+', 'WAR', 'BB%', 'K%', 'EV', 'Barrel%', 'HardHit%']
PIT_STAT_COLUMNS = ['G', 'GS', 'IP', 'W', 'L', 'SV', 'HLD', 'SO', 'BB', 'ERA', 'WHIP', 'FIP',
                    'xERA', 'K/9', 'BB/9', 'HR/9']
BAT_PROJ_COLUMNS = ['PA', 'AB', 'H', 'HR', 'RBI', 'R', 'SB', 'AVG', 'OBP', 'SLG', 'OPS', 'wRC+', 'BB%', 'K%']
PIT_PROJ_COLUMNS = ['IP', 'W', 'L', 'SV', 'HLD', 'SO', 'BB', 'ERA', 'WHIP', 'FIP', 'K/9', 'BB/9']
# Short projection column sets attached to waiver/free-agent lists.
BAT_AVAIL_COLUMNS = ['PA', 'HR', 'RBI', 'R', 'SB', 'AVG', 'OBP', 'SLG', 'OPS', 'wRC+']
PIT_AVAIL_COLUMNS = ['IP', 'W', 'SV', 'HLD', 'SO', 'ERA', 'WHIP', 'K/9']
PROFILE_SYSTEMS = [s for s in PROJECTION_SYSTEMS if s not in PRESEASON_ONLY_SYSTEMS]
FIRST_STATCAST_SEASON = 2015


def clean(v: Any, digits: int = 3) -> float | None:
    """Numeric → rounded float; NaN/inf/non-numeric → None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, digits)


def with_norm(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of ``df`` with a ``_norm`` name-key column."""
    return pd.concat([df, df['Name'].map(norm_name).rename('_norm')], axis=1)


def match_rows(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Rows of ``df`` (which must have ``_norm``) matching ``name``: exact, else 6-char prefix."""
    key = norm_name(name)
    hit = df[df['_norm'] == key]
    if hit.empty:
        hit = df[df['_norm'].str.contains(key[:6], regex=False, na=False)]
    return hit


def stat_dict(row: pd.Series, columns: list[str]) -> dict[str, float | None]:
    """``{col: clean(value)}`` for the columns present in ``row``."""
    return {c: clean(row[c]) for c in columns if c in row.index}


def composite_projection(by_system: dict[str, dict], columns: list[str]) -> dict[str, float]:
    """Average each column across the systems that have a value for it."""
    out = {}
    for c in columns:
        vals = [v[c] for v in by_system.values() if v.get(c) is not None]
        if vals:
            out[c] = round(sum(vals) / len(vals), 3)
    return out


def attach_projections(players: pd.DataFrame, system: str = 'steamer',
                       data: BaseballData | None = None) -> list[dict]:
    """Add a ``projections`` dict to each Yahoo player row (needs ``name`` and ``is_pitcher``).

    Batters get BAT_AVAIL_COLUMNS, pitchers PIT_AVAIL_COLUMNS; ``{}`` when unmatched.
    """
    d = resolve_data(data)
    pools = {False: (with_norm(d.projections('bat', system)), BAT_AVAIL_COLUMNS),
             True: (with_norm(d.projections('pit', system)), PIT_AVAIL_COLUMNS)}
    out = []
    for p in players.to_dict('records'):
        pool, cols = pools[bool(p['is_pitcher'])]
        hit = match_rows(pool, p['name'])
        out.append({**p, 'projections': stat_dict(hit.iloc[0], cols) if not hit.empty else {}})
    return out


def projections_by_system(name: str, is_pitcher: bool, systems: list[str] = PROFILE_SYSTEMS,
                          data: BaseballData | None = None) -> dict[str, dict]:
    """``{system: {stat: value}}`` for every system that projects this player."""
    d = resolve_data(data)
    kind, cols = ('pit', PIT_PROJ_COLUMNS) if is_pitcher else ('bat', BAT_PROJ_COLUMNS)
    out = {}
    for system in systems:
        try:
            pool = with_norm(d.projections(kind, system))
        except Exception:  # system not published (e.g. preseason-only systems mid-season)
            continue
        hit = match_rows(pool, name)
        stats = stat_dict(hit.iloc[0], cols) if not hit.empty else {}
        if any(v is not None for v in stats.values()):
            out[system] = stats
    return out


def stat_history(name: str, is_pitcher: bool, season: int, data: BaseballData | None = None,
                 first_season: int = FIRST_STATCAST_SEASON) -> tuple[int | None, list[dict]]:
    """FanGraphs season lines for a player, newest first.

    Returns ``(fg_id, [{season, stats}])``. The player is identified by name in the most
    recent season he appears in, then all his seasons are pulled by IDfg.
    """
    d = resolve_data(data)
    stats_df = d.pitching(f'{first_season}-{season}') if is_pitcher else d.batting(f'{first_season}-{season}')
    hit = match_rows(with_norm(stats_df), name).sort_values('Season', ascending=False)
    if hit.empty:
        return None, []
    fg_id = int(hit.iloc[0]['IDfg'])
    cols = PIT_STAT_COLUMNS if is_pitcher else BAT_STAT_COLUMNS
    rows = stats_df[stats_df['IDfg'] == fg_id].sort_values('Season', ascending=False)
    return fg_id, [{'season': int(r['Season']), 'stats': stat_dict(r, cols)} for _, r in rows.iterrows()]


def stat_lines(names: pd.Series, stats: pd.DataFrame, columns: list[str], prefix: str = '') -> pd.DataFrame:
    """Left-join ``columns`` of ``stats`` onto ``names`` by normalized name (first match wins).

    Returns a frame aligned to ``names.index`` with columns ``prefix + col``.
    """
    cols = [c for c in columns if c in stats.columns]
    lookup = with_norm(stats)[['_norm', *cols]].drop_duplicates('_norm').set_index('_norm')
    out = lookup.reindex(names.map(norm_name).to_numpy())
    out.index = names.index
    return out.add_prefix(prefix)
