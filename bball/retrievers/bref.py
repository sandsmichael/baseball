"""Baseball-Reference season stats (2008+) via pybaseball."""
import pandas as pd
import pybaseball as pb
from bball.retrievers import nullable_id

FIRST_SEASON = 2008


def _normalize(df: pd.DataFrame, season: int) -> pd.DataFrame:
    df = df.rename(columns={'Tm': 'Team'})
    df.insert(0, 'mlbam_id', nullable_id(df.pop('mlbID')))
    df.insert(2, 'Season', season)
    return df


def batting(season: int) -> pd.DataFrame:
    """Baseball-Reference player batting for one season."""
    return _normalize(pb.batting_stats_bref(season), season)


def pitching(season: int) -> pd.DataFrame:
    """Baseball-Reference player pitching for one season."""
    return _normalize(pb.pitching_stats_bref(season), season)
