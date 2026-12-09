"""Per-pitch arsenal rows, joined on MLB ID and pitch code (never player name)."""
import pandas as pd
from .serializers import col, table

PITCHES = {'FF': 'Four-seam', 'SI': 'Sinker', 'FC': 'Cutter', 'SL': 'Slider', 'ST': 'Sweeper',
           'CU': 'Curveball', 'KC': 'Knuckle curve', 'SV': 'Slurve', 'CH': 'Changeup',
           'FS': 'Splitter', 'FO': 'Forkball', 'KN': 'Knuckleball', 'EP': 'Eephus', 'FA': 'Fastball', 'SC': 'Screwball'}
PERCENTAGES = {'pitch_usage', 'whiff_percent', 'k_percent', 'put_away', 'hard_hit_percent'}
COLUMNS = [('Name', 'Pitcher', 'str'), ('team_name_alt', 'Team', 'str'), ('pitch_name', 'Pitch', 'str'),
           ('pitches', 'Pitches', 'int'), ('pitch_usage', 'Usage%', 'pct'), ('velocity', 'Velo mph', 'dec1'),
           ('spin', 'Spin rpm', 'int'), ('pa', 'PA', 'int'), ('whiff_percent', 'Whiff%', 'pct'),
           ('k_percent', 'K%', 'pct'), ('put_away', 'Put-away%', 'pct'), ('run_value', 'Run value', 'dec1'),
           ('run_value_per_100', 'RV/100', 'dec2'), ('ba', 'AVG', 'rate'), ('est_ba', 'xAVG', 'rate'),
           ('slg', 'SLG', 'rate'), ('est_slg', 'xSLG', 'rate'), ('woba', 'wOBA', 'rate'),
           ('est_woba', 'xwOBA', 'rate'), ('hard_hit_percent', 'HardHit%', 'pct')]


def arsenal(data, season, pitch_type, min_pitches):
    df, refreshing = data.season_snapshot('pitcher_arsenal', season)
    df = df.copy()
    for board, suffix, output in [('pitcher_velo', '_avg_speed', 'velocity'), ('pitcher_spin', '_avg_spin', 'spin')]:
        wide, updating = data.season_snapshot(board, season)
        refreshing = refreshing or updating
        columns = [c for c in wide.columns if c.endswith(suffix)]
        if not df.empty and columns:
            long = wide.melt(id_vars=['mlbam_id'], value_vars=columns, var_name='pitch_type', value_name=output)
            long['pitch_type'] = long['pitch_type'].str.removesuffix(suffix).str.upper()
            df = df.merge(long, on=['mlbam_id', 'pitch_type'], how='left', validate='many_to_one')
    available = sorted(df.pitch_type.dropna().unique()) if 'pitch_type' in df else []
    if not df.empty:
        df = df[df.pitches >= min_pitches]
        if pitch_type:
            df = df[df.pitch_type == pitch_type]
        for key in PERCENTAGES & set(df.columns):
            df[key] = df[key] / 100
        df = df.sort_values('pitches', ascending=False, kind='stable')
    return table(df, [col(*column) for column in COLUMNS], ['mlbam_id', 'pitch_type'],
                 season=season, refreshing=refreshing, min_pitches=min_pitches,
                 pitch_types=[{'value': code, 'label': PITCHES.get(code, code)} for code in available])
