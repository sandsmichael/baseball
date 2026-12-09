"""MLB StatsAPI: season dates, teams, standings, schedule, rosters, people, probables, transactions."""
from datetime import date

import pandas as pd

from bball import http

API = 'https://statsapi.mlb.com/api/v1'
FIRST_SEASON = 1901
LEAGUES = '103,104'  # AL, NL


def get(path: str, **params) -> dict:
    """Raw StatsAPI JSON for ``/api/v1/<path>``."""
    return http.get_json(f'{API}/{path.lstrip("/")}', params)


def season_info(season: int) -> dict:
    """Key dates for a season (``regularSeasonStartDate``, ``regularSeasonEndDate``, ...)."""
    return get(f'seasons/{season}', sportId=1)['seasons'][0]


def teams(season: int) -> pd.DataFrame:
    """MLB clubs active in ``season``."""
    rows = [{
        'team_id': t['id'], 'abbrev': t.get('abbreviation'), 'name': t['name'],
        'team_name': t.get('teamName'), 'location': t.get('locationName'),
        'league': t.get('league', {}).get('name'), 'division': t.get('division', {}).get('name'),
        'venue': t.get('venue', {}).get('name'), 'first_year': t.get('firstYearOfPlay'), 'Season': season,
    } for t in get('teams', sportId=1, season=season)['teams']]
    return pd.DataFrame(rows).sort_values('abbrev', ignore_index=True)


def standings(season: int) -> pd.DataFrame:
    """Regular-season standings, one row per team."""
    data = get('standings', leagueId=LEAGUES, season=season, standingsTypes='regularSeason', hydrate='team')
    rows = []
    for record in data['records']:
        for tr in record['teamRecords']:
            team = tr['team']
            rows.append({
                'team_id': team['id'], 'abbrev': team.get('abbreviation'), 'team': team['name'],
                'league': team.get('league', {}).get('name'), 'division': team.get('division', {}).get('name'),
                'W': tr['wins'], 'L': tr['losses'], 'pct': float(tr['winningPercentage']),
                'GB': tr.get('gamesBack'), 'WCGB': tr.get('wildCardGamesBack'),
                'division_rank': int(tr['divisionRank']) if tr.get('divisionRank') else None,
                'RS': tr.get('runsScored'), 'RA': tr.get('runsAllowed'),
                'run_diff': tr.get('runDifferential'), 'clinched': tr.get('clinchIndicator'), 'Season': season,
            })
    return pd.DataFrame(rows)


def _game_rows(data: dict) -> list[dict]:
    rows = []
    for day in data['dates']:
        for g in day['games']:
            away, home = g['teams']['away'], g['teams']['home']
            rows.append({
                'game_pk': g['gamePk'], 'date': pd.Timestamp(g['officialDate']),
                'start_time': pd.Timestamp(g['gameDate']), 'game_type': g['gameType'],
                'status': g['status']['detailedState'], 'double_header': g.get('doubleHeader'),
                'game_number': g.get('gameNumber'),
                'away_id': away['team']['id'], 'away': away['team']['name'], 'away_score': away.get('score'),
                'home_id': home['team']['id'], 'home': home['team']['name'], 'home_score': home.get('score'),
                'away_probable_id': away.get('probablePitcher', {}).get('id'),
                'away_probable': away.get('probablePitcher', {}).get('fullName'),
                'home_probable_id': home.get('probablePitcher', {}).get('id'),
                'home_probable': home.get('probablePitcher', {}).get('fullName'),
                'venue': g.get('venue', {}).get('name'),
            })
    return rows


def schedule(season: int, game_types: str = 'R') -> pd.DataFrame:
    """Every game of a season with scores and probable pitchers."""
    data = get('schedule', sportId=1, season=season, gameType=game_types, hydrate='probablePitcher')
    df = pd.DataFrame(_game_rows(data))
    if not df.empty:
        df.insert(1, 'Season', season)
    return df


def probables(day: date) -> pd.DataFrame:
    """Games and probable starters for one date."""
    return pd.DataFrame(_game_rows(get('schedule', sportId=1, date=day.isoformat(), hydrate='probablePitcher')))


def _person_row(p: dict) -> dict:
    return {
        'mlbam_id': p['id'], 'Name': p.get('fullName'), 'position': p.get('primaryPosition', {}).get('abbreviation'),
        'bats': p.get('batSide', {}).get('code'), 'throws': p.get('pitchHand', {}).get('code'),
        'birth_date': p.get('birthDate'), 'birth_country': p.get('birthCountry'),
        'height': p.get('height'), 'weight': p.get('weight'), 'debut': p.get('mlbDebutDate'),
        'last_played': p.get('lastPlayedDate'), 'active': p.get('active'),
    }


def rosters(season: int, roster_type: str = 'fullSeason') -> pd.DataFrame:
    """All club rosters for a season (``roster_type``: fullSeason, 40Man, active, ...)."""
    frames = []
    for team_id, abbrev in teams(season)[['team_id', 'abbrev']].itertuples(index=False):
        data = get(f'teams/{team_id}/roster', season=season, rosterType=roster_type, hydrate='person')
        rows = [{**_person_row(r['person']), 'roster_position': r.get('position', {}).get('abbreviation'),
                 'status': r.get('status', {}).get('description'), 'team_id': team_id, 'Team': abbrev}
                for r in data.get('roster', [])]
        frames.append(pd.DataFrame(rows))
    df = pd.concat(frames, ignore_index=True)
    df['Season'] = season
    return df


def people(ids: list[int]) -> pd.DataFrame:
    """Bio rows for MLBAM ids."""
    data = get('people', personIds=','.join(map(str, ids)))
    return pd.DataFrame([_person_row(p) for p in data.get('people', [])])


def transactions(start: date, end: date) -> pd.DataFrame:
    """League transactions (signings, IL moves, trades, ...) between two dates."""
    data = get('transactions', sportId=1, startDate=start.isoformat(), endDate=end.isoformat())
    return pd.DataFrame([{
        'id': t.get('id'), 'date': t.get('date'), 'type': t.get('typeDesc'),
        'mlbam_id': t.get('person', {}).get('id'), 'Name': t.get('person', {}).get('fullName'),
        'team': t.get('toTeam', t.get('fromTeam', {})).get('name'), 'description': t.get('description'),
    } for t in data.get('transactions', [])])
