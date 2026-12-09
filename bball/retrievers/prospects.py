"""FanGraphs prospect board and minor-league season totals."""
import json
import re

import pandas as pd

from bball import http
from bball.retrievers import coerce_numeric


def board_url(season: int) -> str:
    return f'https://www.fangraphs.com/prospects/the-board/{season}-prospect-list'


def parse_board(html: str, season: int, group: str = 'prospect') -> pd.DataFrame:
    script = re.search(r'<script\b[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not script:
        raise ValueError('FanGraphs prospect board data is unavailable')
    page = json.loads(script[1])['props']['pageProps']
    for query in page.get('dehydratedState', {}).get('queries', []):
        key = query.get('queryKey', [])
        if (len(key) > 1 and key[0] == 'prospects/the-board'
                and key[1].get('draft') == f'{season}{group}'):
            rows = query['state']['data']
            df = pd.DataFrame(rows)
            if df.empty:
                return df
            # Keep report text as plain text; the UI must never render provider HTML.
            columns = {'minorMasterId': 'prospect_id', 'playerName': 'Name', 'Team': 'Team',
                       'positionDB': 'Pos', 'mlevel': 'Level', 'cOVR': 'overall_rank',
                       'cORG': 'org_rank', 'cFV': 'FV', 'cETA': 'ETA', 'Age': 'Age', 'cRisk': 'Risk',
                       'BirthDate': 'birth_date', 'PlayerId': 'IDfg', 'Summary': 'scouting_report', 'UPURL': 'source_path', 'Hit': 'Hit', 'Game': 'Game', 'Raw': 'Raw',
                       'Spd': 'Spd', 'Fld': 'Fld', 'FB': 'FB', 'SL': 'SL', 'CB': 'CB',
                       'CH': 'CH', 'SPL': 'SPL', 'CT': 'CT', 'CMD': 'CMD'}
            df = df.reindex(columns=list(columns)).rename(columns=columns).replace('', None)
            df['Age'] = pd.to_numeric(df['Age'], errors='coerce')
            for name in ('overall_rank', 'org_rank'):
                df[name] = pd.to_numeric(df[name], errors='coerce').where(lambda x: x > 0)
            fallback = pd.Series([f'fg:{row.get("UPID") or row.get("ID")}' for row in rows], index=df.index)
            df['prospect_id'] = df['prospect_id'].fillna(fallback)
            df['Season'] = season
            return df.dropna(subset=['prospect_id']).drop_duplicates('prospect_id')
    raise ValueError(f'FanGraphs has not published the {season} {group} board')


def board(season: int) -> pd.DataFrame:
    frame = parse_board(http.get(board_url(season)).text, season)
    if frame.empty:
        return frame
    # The prospect payload also contains graduates. Use FanGraphs' explicit
    # graduate board, not MLB level: a call-up alone does not end eligibility.
    graduates = parse_board(http.get(
        f'https://www.fangraphs.com/prospects/the-board/{season}-graduates').text,
        season, group='graduates')
    ids = graduates['prospect_id'] if not graduates.empty else []
    frame['graduated'] = frame['prospect_id'].isin(ids)
    return frame


def minor_stats(season: int, kind: str) -> pd.DataFrame:
    params = {'stats': kind, 'pos': 'all', 'lg': 'all', 'qual': 0, 'season': season,
              'season1': season, 'level': 0, 'team': 0, 'pageitems': 2000000,
              'pagenum': 1, 'ind': 1, 'type': 0}
    rows = http.get_json('https://www.fangraphs.com/api/leaders/minor-league/data', params)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = coerce_numeric(df)
    return df.rename(columns={'minormasterid': 'prospect_id', 'aLevel': 'StatsLevel'})
