"""FanGraphs JSON API: player and team leaderboards (1871+) and projections."""
import json
import re

import pandas as pd
import requests

from bball import http
from bball.retrievers import coerce_numeric, nullable_id

LEADERS_URL = 'https://www.fangraphs.com/api/leaders/major-league/data'
PROJECTIONS_URL = 'https://www.fangraphs.com/api/projections'

FIRST_SEASON = 1871
STATS = ('bat', 'pit')

# Depth Charts ('fangraphs') and the rest-of-season systems are only published in-season.
PROJECTION_SYSTEMS = ('steamer', 'steamerr', 'zips', 'zipsdc', 'atc', 'thebat', 'thebatx', 'fangraphs')


def _check_stats(stats: str) -> None:
    if stats not in STATS:
        raise ValueError(f"stats must be one of {STATS}, got {stats!r}")


def leaderboard(stats: str, season: int, teams: bool = False) -> pd.DataFrame:
    """Every player (or team, if ``teams``) row for one season, all ~475/~545 columns."""
    _check_stats(stats)
    params = {
        'pos': 'all', 'stats': stats, 'lg': 'all', 'qual': 0, 'season': season, 'season1': season,
        'month': 0, 'team': '0,ts' if teams else 0, 'pageitems': 2_000_000_000, 'pagenum': 1,
        'ind': 1, 'type': 8,
    }
    df = pd.DataFrame(http.get_json(LEADERS_URL, params)['data'])
    if df.empty:
        return df
    return normalize_teams(df) if teams else normalize_players(df)


def projections(stats: str, system: str) -> pd.DataFrame:
    """Current projections for one system (see ``PROJECTION_SYSTEMS``)."""
    _check_stats(stats)
    params = {'type': system, 'stats': stats, 'pos': 'all', 'team': 0, 'players': 0, 'lg': 'all'}
    # Read year and rows from the same page snapshot: the JSON API omits the year.
    snapshot = None
    try:
        html = http.get('https://www.fangraphs.com/projections', params).text
        snapshot = projection_page_snapshot(html, stats, system)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass  # Keep projections available if page metadata cannot be read.
    rows, season = snapshot if snapshot is not None else (http.get_json(PROJECTIONS_URL, params), None)
    df = pd.DataFrame(rows)
    df.attrs['projection_season_checked'] = True
    if season is not None:
        df.attrs['projection_season'] = season
    if df.empty:
        return df
    df = coerce_numeric(df)
    df.insert(0, 'IDfg', nullable_id(df['playerid']))
    df.insert(1, 'mlbam_id', nullable_id(df['xMLBAMID']))
    df.insert(2, 'Name', df.pop('PlayerName'))
    df.insert(3, 'Team', df.pop('Team').fillna(''))
    return df.drop(columns=['xMLBAMID'])


def projection_page_snapshot(html: str, stats: str, system: str) -> tuple[list, int] | None:
    """Extract a matching provider's rows and the explicit projection year, never nav years."""
    title = re.search(r'<title\b[^>]*>\s*(\d{4})\s+Projections\s*[-–]', html, re.I)
    script = re.search(r'<script\b[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not title or not script:
        return None
    page = json.loads(script.group(1))['props']['pageProps']
    for query in page.get('dehydratedState', {}).get('queries', []):
        key = query.get('queryKey', [])
        if (len(key) >= 2 and key[0] == '/projections' and isinstance(key[1], dict)
                and key[1].get('stats') == stats and key[1].get('type') == system):
            rows = query.get('state', {}).get('data')
            if isinstance(rows, list):
                return rows, int(title.group(1))
    return None


def normalize_players(df: pd.DataFrame) -> pd.DataFrame:
    """Plain-text Name/Team, int ``IDfg``, nullable ``mlbam_id``, int ``Season``; other columns untouched."""
    df = coerce_numeric(df.drop(columns=['Name', 'Team']))
    front = pd.DataFrame({
        'IDfg': df.pop('playerid').astype('int64'),
        'mlbam_id': nullable_id(df.pop('xMLBAMID')),
        'Name': df.pop('PlayerName'),
        'Team': df.pop('TeamNameAbb'),
        'Season': df.pop('Season').astype('int64'),
    })
    return pd.concat([front, df], axis=1)


def normalize_teams(df: pd.DataFrame) -> pd.DataFrame:
    """Team rows: plain ``Team`` abbrev, ``teamid``, int ``Season``; player-only id/name columns dropped."""
    player_cols = ['Name', 'Team', 'PlayerName', 'PlayerNameRoute', 'playerid', 'xMLBAMID', 'TeamName']
    df = coerce_numeric(df.drop(columns=[c for c in player_cols if c in df.columns]))
    front = pd.DataFrame({
        'Team': df.pop('TeamNameAbb'),
        'teamid': df.pop('teamid'),
        'Season': df.pop('Season').astype('int64'),
    })
    return pd.concat([front, df], axis=1)
