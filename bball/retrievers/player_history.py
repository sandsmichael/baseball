"""Regular-season MLB/MiLB history, preserving each season/team/level split."""
from math import isfinite

import pandas as pd

from bball.retrievers import mlb

LEVELS = {1: 'MLB', 11: 'AAA', 12: 'AA', 13: 'A+', 14: 'A', 15: 'A-', 16: 'Rookie'}
COMMON = {'age': 'Age', 'gamesPlayed': 'G', 'runs': 'R', 'hits': 'H', 'homeRuns': 'HR',
          'baseOnBalls': 'BB', 'strikeOuts': 'SO'}
BATTING = {'plateAppearances': 'PA', 'atBats': 'AB', 'doubles': '2B', 'triples': '3B',
           'rbi': 'RBI', 'stolenBases': 'SB', 'caughtStealing': 'CS', 'avg': 'AVG',
           'obp': 'OBP', 'slg': 'SLG', 'ops': 'OPS'}
PITCHING = {'gamesStarted': 'GS', 'wins': 'W', 'losses': 'L', 'saves': 'SV',
            'inningsPitched': 'IP', 'earnedRuns': 'ER', 'era': 'ERA', 'whip': 'WHIP',
            'strikeoutsPer9Inn': 'K/9', 'walksPer9Inn': 'BB/9'}


def number(value):
    try:
        n = float(value)
        return n if isfinite(n) else None
    except (ValueError, TypeError):
        return None


def parse_history(payload, sport_id):
    rows = []
    for group in payload.get('stats', []):
        kind = {'hitting': 'bat', 'pitching': 'pit'}.get(group.get('group', {}).get('displayName'))
        if kind is None:
            continue
        for split in group.get('splits', []):
            if split.get('gameType', 'R') != 'R' or split.get('sport', {}).get('id', sport_id) != sport_id:
                continue
            year = number(split.get('season'))
            if year is None or year != int(year):
                continue
            team = split.get('team') or {}
            stat = split.get('stat', {})
            row = {'Kind': kind, 'Season': int(year), 'Level': LEVELS[sport_id],
                   'League': split.get('league', {}).get('name'), 'Team': team.get('name') or 'All teams',
                   'team_id': team.get('id'), 'sport_id': sport_id,
                   '_total': bool(split.get('isTotal')) or not team.get('id')}
            row.update({key: number(stat.get(source)) for source, key in
                        {**COMMON, **(BATTING if kind == 'bat' else PITCHING)}.items()})
            if kind == 'bat':
                for key, count in [('BB%', row.get('BB')), ('K%', row.get('SO'))]:
                    row[key] = count / row['PA'] if count is not None and row.get('PA') else None
            rows.append(row)
    # A provider total is redundant if team splits already cover the same year/level.
    split_groups = {(r['Kind'], r['Season']) for r in rows if not r['_total']}
    return [r for r in rows if not r['_total'] or (r['Kind'], r['Season']) not in split_groups]


def history(mlbam_id: int) -> pd.DataFrame:
    rows = []
    for sport_id in LEVELS:
        payload = mlb.get(f'people/{mlbam_id}/stats', stats='yearByYear',
                          group='hitting,pitching', sportId=sport_id, gameType='R')
        rows.extend(parse_history(payload, sport_id))
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    order = {'Rookie': 0, 'A-': 1, 'A': 2, 'A+': 3, 'AA': 4, 'AAA': 5, 'MLB': 6}
    frame['_level_order'] = frame.Level.map(order)
    return (frame.drop_duplicates(['Kind', 'Season', 'sport_id', 'team_id'])
            .sort_values(['Season', '_level_order', 'Team'], kind='stable')
            .drop(columns=['_level_order', '_total']).reset_index(drop=True))
