"""Shared year-by-year response for prospect and MLB player pages."""
import requests
from fastapi import HTTPException

from bball.research import player_history
from .serializers import col, table

COLUMNS = {
    'bat': ['G', 'PA', 'AB', 'R', 'H', '2B', '3B', 'HR', 'RBI', 'SB', 'BB%', 'K%', 'AVG', 'OBP', 'SLG', 'OPS'],
    'pit': ['G', 'GS', 'W', 'L', 'SV', 'IP', 'H', 'ER', 'HR', 'BB', 'SO', 'ERA', 'WHIP', 'K/9', 'BB/9'],
}


def response(data, player_id, through_season=None):
    if not player_id:
        return {'status': 'unresolved', 'message': 'Could not uniquely match this player to MLB/MiLB records.', 'stats': {}}
    try:
        frame = player_history.history(data, int(player_id))
    except (requests.RequestException, ValueError) as exc:
        raise HTTPException(503, 'Season-by-season stats are temporarily unavailable. Please retry.') from exc
    if through_season and not frame.empty:
        frame = frame.loc[frame.Season <= through_season]
    stats = {}
    for kind, keys in COLUMNS.items():
        rows = frame.loc[frame.Kind == kind] if not frame.empty else frame
        columns = [col('Season', 'Year', 'int'), col('Level', 'Level', 'str'),
                   col('League', 'League', 'str'), col('Team', 'Team', 'str'), col('Age', fmt='int')]
        columns.extend(col(key, fmt='dec1' if key == 'IP' else None) for key in keys)
        stats[kind] = table(rows, columns)
    return {'status': 'available', 'mlbam_id': int(player_id), 'stats': stats,
            'source_url': f'https://www.mlb.com/player/{int(player_id)}',
            'updated_at': data.store.updated_at('mlb', 'player_history', f'{int(player_id)}_v1').isoformat()}
