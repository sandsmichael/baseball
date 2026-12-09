"""Stored Statcast release measurements, kept separate from FanGraphs pitch models."""
from datetime import datetime
import io

import pandas as pd

from bball import http
from .player_visuals import number

CODES = {'FA': ['FF'], 'FT': ['FT'], 'FC': ['FC'], 'FS': ['FS'], 'FO': ['FO'], 'SI': ['SI'],
         'SL': ['SL', 'ST'], 'SLO': ['SL'], 'ST': ['ST'], 'CU': ['CU', 'SV'], 'CUO': ['CU'],
         'CV': ['SV'], 'KC': ['KC'], 'EP': ['EP'], 'CH': ['CH'], 'SC': ['SC'], 'KN': ['KN'], 'UN': ['UN']}


def summarize(frame):
    extension = pd.to_numeric(frame.get('release_extension', pd.Series(dtype=float)), errors='coerce')
    distance = pd.to_numeric(frame.get('release_pos_y', pd.Series(dtype=float)), errors='coerce')
    # Physical measurements only; retain valid measurements independently.
    extension = extension.where((extension >= 0) & (extension < 60.5))
    distance = distance.where((distance > 0) & (distance <= 60.5))
    derived = not distance.notna().any() and extension.notna().any()
    if derived:
        distance = 60.5 - extension
    return dict(extension=number(extension.mean()), distance=number(distance.mean()),
                extension_pitches=int(extension.notna().sum()), distance_pitches=int(distance.notna().sum()),
                distance_derived=bool(derived))


def release(data, player_id, season):
    ids = data._resolve(player_id)
    mlbam = ids.get('mlbam_id')
    if season < 2015 or pd.isna(mlbam):
        return {'season': season, 'overall': summarize(pd.DataFrame()), 'pitches': {}}
    mlbam = int(mlbam)

    def fetch():
        response = http.get('https://baseballsavant.mlb.com/statcast_search/csv', {
            'all': 'true', 'type': 'details', 'player_type': 'pitcher',
            'hfSea': f'{season}|', 'hfGT': 'R|', 'pitchers_lookup[]': mlbam,
        }, timeout=30)
        if not response.content.strip():
            return pd.DataFrame(columns=['pitcher', 'game_year', 'game_type', 'pitch_type'])
        return pd.read_csv(io.StringIO(response.content.decode('utf-8-sig')), low_memory=False)

    frame = data._cached('savant', 'player_release', f'{mlbam}_{season}', fetch,
                         final_after=datetime(season, 11, 15))
    if not frame.empty:
        frame = frame[frame.pitcher.eq(mlbam) & frame.game_year.eq(season) & frame.game_type.eq('R')]
    return dict(season=season, source='Baseball Savant / Statcast', overall=summarize(frame),
                pitches={key: summarize(frame[frame.pitch_type.isin(codes)])
                         for key, codes in CODES.items()} if not frame.empty else {})
