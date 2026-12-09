"""Pitch-level Statcast (2015+) via Baseball Savant search, fetched by date range."""
from datetime import date

import pandas as pd
import pybaseball as pb

FIRST_SEASON = 2015


def pitches(start: date, end: date) -> pd.DataFrame:
    """Every pitch thrown from ``start`` to ``end`` inclusive (~4-5k rows per full day).

    Keep ranges short (a week or less): Savant caps each underlying query and
    the full frame has ~118 columns.
    """
    df = pb.statcast(start_dt=start.isoformat(), end_dt=end.isoformat(), verbose=False)
    if df is None or df.empty:
        return pd.DataFrame()
    df['game_date'] = pd.to_datetime(df['game_date'])
    return df.sort_values(['game_date', 'game_pk', 'at_bat_number', 'pitch_number'], ignore_index=True)
