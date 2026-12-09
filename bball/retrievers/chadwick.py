"""Chadwick Bureau register: cross-reference of MLBAM, FanGraphs, Baseball-Reference and Retrosheet ids."""
import pandas as pd
import pybaseball as pb

from bball.retrievers import nullable_id


def register() -> pd.DataFrame:
    """One row per major leaguer with ``mlbam_id``, ``IDfg``, ``bbref_id``, ``retro_id``, name and years."""
    df = pb.chadwick_register()
    return pd.DataFrame({
        'mlbam_id': nullable_id(df['key_mlbam']),
        'IDfg': nullable_id(df['key_fangraphs']),
        'bbref_id': df['key_bbref'],
        'retro_id': df['key_retro'],
        'name_first': df['name_first'],
        'name_last': df['name_last'],
        'Name': df['name_first'].fillna('').str.cat(df['name_last'].fillna(''), sep=' ').str.strip(),
        'first_season': nullable_id(df['mlb_played_first']),
        'last_season': nullable_id(df['mlb_played_last']),
    })
