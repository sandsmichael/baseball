"""Baseball Savant (Statcast) season leaderboards, 2015+.

Every frame is normalized to lead with ``mlbam_id``, ``Name`` ("First Last") and ``Season``;
the remaining columns keep Savant's names.
"""
import io
import logging
from collections.abc import Callable

import pandas as pd
import pybaseball as pb

from bball import http
from bball.retrievers import nullable_id

log = logging.getLogger(__name__)

SAVANT = 'https://baseballsavant.mlb.com'
FIRST_SEASON = 2015

ID_COLUMNS = ('player_id', 'pitcher', 'entity_id', 'id')
NAME_COLUMNS = ('last_name, first_name', 'entity_name', 'name')
DROP_COLUMNS = ('year',)


def _csv(path: str, params: dict) -> pd.DataFrame:
    text = http.get(f'{SAVANT}{path}', {**params, 'csv': 'true'}).content.decode('utf-8-sig')
    return pd.read_csv(io.StringIO(text))


def _first_last(name: pd.Series) -> pd.Series:
    """'Judge, Aaron' -> 'Aaron Judge'."""
    parts = name.astype(str).str.split(', ', n=1)
    return parts.str[1].fillna('').str.cat(parts.str[0], sep=' ').str.strip()


def normalize(df: pd.DataFrame, season: int) -> pd.DataFrame:
    """Lead with ``mlbam_id``/``Name``/``Season``; drop Savant's own id/name/year columns."""
    id_col = next(c for c in ID_COLUMNS if c in df.columns)
    name_col = next((c for c in NAME_COLUMNS if c in df.columns), None)
    front = pd.DataFrame({
        'mlbam_id': nullable_id(df[id_col]),
        'Name': _first_last(df[name_col]) if name_col else pd.NA,
        'Season': season,
    }, index=df.index)
    rest = df.drop(columns=[c for c in (id_col, name_col, *DROP_COLUMNS) if c in df.columns])
    return pd.concat([front, rest], axis=1)


def batter_exitvelo(season: int) -> pd.DataFrame:
    """Exit velocity, launch angle and barrels per batter."""
    return normalize(pb.statcast_batter_exitvelo_barrels(season, minBBE=1), season)


def batter_expected(season: int) -> pd.DataFrame:
    """xBA / xSLG / xwOBA per batter."""
    return normalize(pb.statcast_batter_expected_stats(season, minPA=1), season)


def sprint_speed(season: int) -> pd.DataFrame:
    """Sprint speed and home-to-first times."""
    return normalize(pb.statcast_sprint_speed(season, min_opp=1), season)


def bat_tracking(season: int) -> pd.DataFrame:
    """Bat speed, swing length, squared-up and blast rates (2023+; empty before)."""
    params = {'seasonStart': season, 'seasonEnd': season, 'gameType': 'Regular', 'type': 'batter',
              'minSwings': 1, 'minGroupSwings': 1}
    return normalize(_csv('/leaderboard/bat-tracking', params), season)


def pitcher_exitvelo(season: int) -> pd.DataFrame:
    """Exit velocity and barrels allowed per pitcher."""
    return normalize(pb.statcast_pitcher_exitvelo_barrels(season, minBBE=1), season)


def pitcher_expected(season: int) -> pd.DataFrame:
    """Expected stats against plus ERA / xERA per pitcher."""
    return normalize(pb.statcast_pitcher_expected_stats(season, minPA=1), season)


def pitcher_arsenal(season: int) -> pd.DataFrame:
    """Per pitch type outcomes (one row per pitcher x pitch type)."""
    return normalize(pb.statcast_pitcher_arsenal_stats(season, minPA=1), season)


def pitcher_spin(season: int) -> pd.DataFrame:
    """Average spin rate by pitch type, wide (``ff_avg_spin`` ...)."""
    return normalize(pb.statcast_pitcher_pitch_arsenal(season, minP=1, arsenal_type='avg_spin'), season)


def pitcher_velo(season: int) -> pd.DataFrame:
    """Average velocity by pitch type, wide (``ff_avg_speed`` ...)."""
    return normalize(pb.statcast_pitcher_pitch_arsenal(season, minP=1, arsenal_type='avg_speed'), season)


def outs_above_average(season: int) -> pd.DataFrame:
    """Fielder OAA, all positions (2016+)."""
    return normalize(pb.statcast_outs_above_average(season, 'all', min_att=1), season)


def catcher_framing(season: int) -> pd.DataFrame:
    """Catcher framing runs by zone (qualified catchers)."""
    params = {'type': 'catcher', 'seasonStart': season, 'seasonEnd': season, 'team': '', 'min': 'q'}
    return normalize(_csv('/leaderboard/catcher-framing', params), season)


def catcher_poptime(season: int) -> pd.DataFrame:
    """Catcher pop time and arm strength."""
    return normalize(pb.statcast_catcher_poptime(season, min_2b_att=1, min_3b_att=0), season)


# name -> (retriever, first season with data)
LEADERBOARDS: dict[str, tuple[Callable[[int], pd.DataFrame], int]] = {
    'batter_exitvelo': (batter_exitvelo, 2015),
    'batter_expected': (batter_expected, 2015),
    'sprint_speed': (sprint_speed, 2015),
    'bat_tracking': (bat_tracking, 2023),
    'pitcher_exitvelo': (pitcher_exitvelo, 2015),
    'pitcher_expected': (pitcher_expected, 2015),
    'pitcher_arsenal': (pitcher_arsenal, 2017),
    'pitcher_spin': (pitcher_spin, 2015),
    'pitcher_velo': (pitcher_velo, 2015),
    'outs_above_average': (outs_above_average, 2016),
    'catcher_framing': (catcher_framing, 2015),
    'catcher_poptime': (catcher_poptime, 2015),
}


def leaderboard(name: str, season: int) -> pd.DataFrame:
    """Fetch one leaderboard by name; seasons before it existed return an empty frame."""
    fetch, first = LEADERBOARDS[name]
    if season < first:
        return pd.DataFrame(columns=['mlbam_id', 'Name', 'Season'])
    return fetch(season)
