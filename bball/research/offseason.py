"""Live international and fall/winter baseball, sourced from MLB StatsAPI."""
from datetime import date, datetime, timezone

import requests

API = 'https://statsapi.mlb.com/api/v1'
LEAGUES = [
    {'id': 131, 'name': 'Dominican Republic', 'code': 'LIDOM', 'sport': 17, 'cycle': 'Winter'},
    {'id': 132, 'name': 'Mexico · Pacific', 'code': 'LMP', 'sport': 17, 'cycle': 'Winter'},
    {'id': 135, 'name': 'Venezuela', 'code': 'LVBP', 'sport': 17, 'cycle': 'Winter'},
    {'id': 133, 'name': 'Puerto Rico', 'code': 'LBPRC', 'sport': 17, 'cycle': 'Winter'},
    {'id': 119, 'name': 'Arizona Fall League', 'code': 'AFL', 'sport': 17, 'cycle': 'Fall'},
    {'id': 595, 'name': 'Australia', 'code': 'ABL', 'sport': 17, 'cycle': 'Summer (Southern Hemisphere)'},
    {'id': 125, 'name': 'Mexico · Summer', 'code': 'LMB', 'sport': 23, 'cycle': 'Summer'},
    {'id': 162, 'name': 'Caribbean Series', 'code': 'CS', 'sport': 17, 'cycle': 'Winter'},
]


def get(path, **params):
    response = requests.get(f'{API}/{path}', params=params, timeout=20)
    response.raise_for_status()
    return response.json()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def catalog():
    rows = []
    for league in LEAGUES:
        rows.append(dict(league))
    # Season IDs for cross-year leagues come from the provider, not calendar-year guesses.
    for sport in (17, 23):
        for info in get('league', sportId=sport).get('leagues', []):
            for row in rows:
                if row['id'] == info['id']:
                    row.update(season=int(info['season']), state=info.get('seasonState'),
                               dates=info.get('seasonDateInfo', {}))
    return {'leagues': rows, 'updated_at': stamp()}


def schedule(league, day: date):
    data = get('schedule', sportId=league['sport'], leagueId=league['id'],
               date=day.isoformat(), hydrate='linescore')
    games = []
    for block in data.get('dates', []):
        for g in block.get('games', []):
            line = g.get('linescore', {})
            games.append({'id': g['gamePk'], 'start': g['gameDate'],
                          'status': g['status']['detailedState'],
                          'live': g['status']['abstractGameState'] == 'Live',
                          'inning': ' '.join(str(v) for v in [line.get('inningState'), line.get('currentInningOrdinal')] if v),
                          'teams': [{'name': g['teams'][side]['team']['name'],
                                     'score': g['teams'][side].get('score')} for side in ('away', 'home')],
                          'venue': g.get('venue', {}).get('name')})
    return {'games': games, 'updated_at': stamp()}


def stats(league, season, group, game_type):
    splits, offset = [], 0
    while True:
        data = get('stats', stats='season', group=group, leagueIds=league['id'],
                   sportIds=league['sport'], season=season, gameType=game_type,
                   playerPool='ALL', limit=1000, offset=offset)
        blocks = data.get('stats', [])
        if not blocks:
            break
        block = blocks[0]
        batch = block.get('splits', [])
        splits.extend(batch)
        offset += len(batch)
        if not batch or offset >= block.get('totalSplits', offset):
            break
    rows = [{'id': s['player']['id'], 'name': s['player']['fullName'],
             'team': s.get('team', {}).get('name', 'All teams'),
             'position': s.get('position', {}).get('abbreviation'),
             'stats': s['stat']} for s in splits]
    return {'rows': rows, 'updated_at': stamp()}


def boxscore(game_id):
    data = get(f'game/{game_id}/boxscore')
    rows = []
    for side in ('away', 'home'):
        team = data.get('teams', {}).get(side, {})
        for player in team.get('players', {}).values():
            for group in ('batting', 'pitching'):
                stat = player.get('stats', {}).get(group, {})
                if stat:
                    rows.append({'id': player['person']['id'], 'name': player['person']['fullName'],
                                 'team': team.get('team', {}).get('name'), 'group': group, 'stats': stat})
    return {'rows': rows, 'updated_at': stamp()}
