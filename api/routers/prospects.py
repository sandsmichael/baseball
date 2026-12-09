"""Prospect rankings, scouting values, minor-league stats and research briefs."""
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from bball import config
from bball.retrievers.prospects import board_url
from ..deps import get_data
from ..serializers import col, table, series_dict

router = APIRouter(prefix='/api/research/prospects', tags=['prospects'])
TOOLS = {'Hit': 'Hit', 'Game': 'Game power', 'Raw': 'Raw power', 'Spd': 'Speed', 'Fld': 'Fielding',
         'FB': 'Fastball', 'SL': 'Slider', 'CB': 'Curveball', 'CH': 'Changeup',
         'SPL': 'Splitter', 'CT': 'Cutter', 'CMD': 'Command'}


def research_brief(row: pd.Series) -> str:
    rank = row.get('overall_rank')
    ranking = f'No. {int(rank)} overall' if pd.notna(rank) else 'No published overall rank'
    fv, eta, risk = (row.get(k) for k in ('FV', 'ETA', 'Risk'))
    parts = [f'{ranking}; {row.get("Team") or "unlisted organization"}, {row.get("Pos") or "position unavailable"}.']
    if pd.notna(fv):
        parts.append(f'FanGraphs assigns a {fv} future-value grade on its 20–80 scouting scale.')
    if pd.notna(eta):
        parts.append(f'Listed MLB arrival/eligibility year: {eta}.')
    if pd.notna(risk):
        parts.append(f'Outcome uncertainty: {risk}.')
    grades = [f'{label.lower()} {row[key]}' for key, label in TOOLS.items() if pd.notna(row.get(key))]
    if grades:
        parts.append('Present / future tool grades: ' + '; '.join(grades) + '.')
    parts.append('Development priorities: compare present and future tools, then check workload and performance at each level. Grades are scouting estimates, not guaranteed production.')
    return ' '.join(parts)


@router.get('')
def prospects(view: Literal['rankings', 'stats', 'values', 'reports'] = 'rankings',
              season: int | None = None, kind: Literal['bat', 'pit'] = 'bat'):
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, f'season must be between 2020 and {config.CURRENT_SEASON}')
    data = get_data()
    try:
        df = data.prospects(season).copy()
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    if df.empty:
        return table(df, [], season=season, source_url=board_url(season), updated_at=None)
    is_pitcher = df['Pos'].fillna('').str.contains(r'(?:^|/)(?:LHP|RHP|SP|RP|P|MIRP|SIRP)(?:/|$)', regex=True)
    df = df[is_pitcher if kind == 'pit' else ~is_pitcher].copy()
    if df.empty:
        return table(df, [], season=season, source_url=board_url(season), updated_at=None)
    df = df.sort_values(['overall_rank', 'org_rank'], na_position='last', kind='stable')
    df['report'] = df.apply(research_brief, axis=1)
    df['source_url'] = df['source_path'].map(
        lambda path: f'https://www.fangraphs.com{path}' if isinstance(path, str)
        and path.startswith('/players/') else board_url(season))
    identity = [col('overall_rank', 'Overall rank', 'int'), col('org_rank', 'Org rank', 'int'),
                col('Name'), col('Team'), col('Pos'), col('Level', fmt='str')]
    values = [col('FV', 'Future value', 'str'), col('ETA', fmt='str'), col('Risk', fmt='str')]
    columns = [*identity, *values]
    if view == 'rankings':
        columns.insert(next(i for i, c in enumerate(columns) if c['key'] == 'ETA') + 1, col('Age', fmt='dec1'))
        from bball.collectables import prospect_prices
        prices = prospect_prices.read_all(data.store, season)
        for bucket, label in [('raw', 'Raw'), ('psa9', 'PSA 9'), ('psa10', 'PSA 10')]:
            for key, suffix, fmt in [('median', 'median ($)', 'dec2'), ('count', 'listings', 'int')]:
                field = f'bowman_499_{bucket}_{key}'
                df[field] = df['prospect_id'].astype(str).map(
                    lambda pid: prices.get(pid, {}).get(bucket, {}).get(key))
                columns.append(col(field, f'/499 {label} {suffix}', fmt))
        df['bowman_499_as_of'] = df['prospect_id'].astype(str).map(lambda pid: prices.get(pid, {}).get('as_of'))
        columns.append(col('bowman_499_as_of', 'Price as of', 'str'))
    elif view == 'stats':
        stats = data.prospect_stats(season, kind)
        keys = (['G', 'PA', 'HR', 'SB', 'BB%', 'K%', 'AVG', 'OBP', 'SLG', 'OPS', 'wRC+']
                if kind == 'bat' else ['G', 'GS', 'IP', 'SO', 'BB', 'K/9', 'BB/9', 'ERA', 'WHIP', 'FIP'])
        if stats.empty:
            df = df.iloc[:0]
        else:
            # The provider's all-level totals are already aggregated; never sum rate stats.
            df = df.merge(stats[['prospect_id', *[k for k in ['StatsLevel', *keys] if k in stats]]],
                          on='prospect_id', how='inner', validate='one_to_one')
        columns = [*identity[:5], col('StatsLevel', 'Levels played', 'str'),
                   *[col(k, fmt='int' if k == 'wRC+' else None) for k in keys]]
    elif view == 'values':
        for key, label in TOOLS.items():
            if (key in ('Hit', 'Game', 'Raw', 'Spd', 'Fld')) != (kind == 'bat'):
                continue
            grades = df[key].astype('string').str.split('/', n=1, expand=True).reindex(columns=[0, 1])
            for index, period in enumerate(('current', 'future')):
                field = f'{key}_{period}'
                df[field] = pd.to_numeric(grades[index].astype('string').str.strip(), errors='coerce')
                columns.append(col(field, f'{label} ({period})', 'int'))
    elif view == 'reports':
        columns = [*identity, col('scouting_report', 'FanGraphs scouting report', 'str')]
    updated = data.store.updated_at('fangraphs', 'prospects', season)
    return table(df, columns, ['prospect_id', 'source_url', 'report', 'FV', 'ETA', 'Risk'],
                 season=season, source_url=board_url(season), updated_at=updated.isoformat() if updated else None)


@router.get('/pipeline-grades')
def pipeline_grades(season: int | None = None, list_id: str | None = None):
    from bball.research import pipeline, watchlist
    from ..serializers import clean
    data = get_data()
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, 'Invalid prospect season')
    if list_id is None:
        players = data.prospects(season).to_dict('records')
        return clean({'rows': pipeline.grade_rows(data, players, season) if players else {}})
    check_watchlist(list_id)
    by_season = {}
    for entry in watchlist.entries(data.store, list_id):
        snapshot = watchlist.read(data.store, entry['prospect_id'], list_id)
        by_season.setdefault(snapshot['season'], []).append({**snapshot['player'], 'prospect_id': entry['prospect_id']})
    rows = {}
    for year, players in by_season.items():
        rows.update(pipeline.grade_rows(data, players, year))
    return clean({'rows': rows})


@router.get('/players/{prospect_id}')
def prospect_player(prospect_id: str, season: int | None = None):
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, 'Invalid prospect season')
    data = get_data()
    board = data.prospects(season)
    match = board[board['prospect_id'] == prospect_id] if not board.empty else board
    if match.empty:
        raise HTTPException(404, 'Prospect not found on this season’s board')
    player = series_dict(match.iloc[0])
    player['source_url'] = board_url(season)
    path = player.get('source_path')
    if isinstance(path, str) and path.startswith('/players/'):
        player['source_url'] = 'https://www.fangraphs.com' + path
    stats = {}
    for kind, keys in {
        'bat': ['StatsLevel', 'G', 'PA', 'AB', 'H', 'HR', 'R', 'RBI', 'SB', 'BB%', 'K%', 'AVG', 'OBP', 'SLG', 'OPS', 'wRC+'],
        'pit': ['StatsLevel', 'G', 'GS', 'IP', 'W', 'L', 'SV', 'SO', 'BB', 'K/9', 'BB/9', 'ERA', 'WHIP', 'FIP'],
    }.items():
        frame = data.prospect_stats(season, kind)
        if not frame.empty:
            frame = frame[frame['prospect_id'] == prospect_id]
        stats[kind] = table(frame, [col(k, fmt='str' if k == 'StatsLevel' else None) for k in keys])
    return {'player': player, 'season': season, 'stats': stats,
            'tools': [{'key': k, 'label': label, 'grades': player.get(k)} for k, label in TOOLS.items()
                      if player.get(k)]}


@router.get('/players/{prospect_id}/stats-history')
def prospect_stats_history(prospect_id: str, season: int | None = None, list_id: str | None = None):
    import requests
    from bball.research import player_history, watchlist
    from ..player_history import response
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, 'Invalid prospect season')
    data = get_data()
    if list_id is not None:
        snapshot = watchlist.read(data.store, prospect_id, list_id)
        if snapshot is None:
            raise HTTPException(404, 'Saved prospect not found')
        player = snapshot['player']
        season = snapshot['season']
    else:
        board = data.prospects(season)
        match = board.loc[board.prospect_id == prospect_id] if not board.empty else board
        if match.empty:
            raise HTTPException(404, 'Prospect not found on this season’s board')
        player = series_dict(match.iloc[0])
    try:
        player_id = player_history.resolve_prospect(data, player)
    except (requests.RequestException, ValueError) as exc:
        raise HTTPException(503, 'Player history lookup is temporarily unavailable. Please retry.') from exc
    return response(data, player_id, season)


@router.get('/players/{prospect_id}/pipeline')
def pipeline_report(prospect_id: str, season: int | None = None, list_id: str | None = None):
    """Independent provider report; failures do not block FanGraphs or listing scans."""
    from bball.research import pipeline, watchlist
    from ..serializers import clean
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, 'Invalid prospect season')
    data = get_data()
    if list_id is not None:
        try:
            snapshot = watchlist.read(data.store, prospect_id, list_id)
            player = snapshot['player']
            season = snapshot['season']
        except KeyError as exc:
            raise HTTPException(404, 'Prospect is not on the watchlist') from exc
    else:
        board = data.prospects(season)
        match = board.loc[board.prospect_id.astype(str) == prospect_id] if not board.empty else board
        if match.empty:
            raise HTTPException(404, 'Prospect not found on this season’s board')
        player = series_dict(match.iloc[0])
    try:
        return clean(pipeline.report(data, player, season))
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal['prospects', 'cards'] = 'prospects'


def check_watchlist(list_id: str):
    from bball.research import watchlist
    match = next((item for item in watchlist.lists(get_data().store) if item['id'] == list_id), None)
    if match is None:
        raise HTTPException(404, 'Watchlist not found')


@router.get('/watchlists')
def watchlists():
    from bball.research import watchlist
    return {'rows': watchlist.lists(get_data().store)}


@router.post('/watchlists', status_code=201)
def create_watchlist(body: WatchlistCreate):
    from bball.research import watchlist
    try:
        return watchlist.create_list(get_data().store, body.name, body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/watchlist')
def prospect_watchlist(list_id: str = 'prospects'):
    check_watchlist(list_id)
    from bball.research import watchlist
    return {'rows': watchlist.entries(get_data().store, list_id)}


@router.put('/watchlist/{prospect_id}')
def watch_prospect(prospect_id: str, season: int | None = None, list_id: str = 'prospects'):
    check_watchlist(list_id)
    from bball.research import watchlist
    store = get_data().store
    try:
        watchlist.read(store, prospect_id, list_id)
    except KeyError:
        snapshot = prospect_player(prospect_id, season)
        watchlist.save(store, prospect_id, snapshot, list_id)
    return {'rows': watchlist.entries(store, list_id)}


@router.get('/watchlist/{prospect_id}')
def watched_prospect(prospect_id: str, list_id: str = 'prospects'):
    check_watchlist(list_id)
    from bball.research import watchlist
    try:
        return watchlist.read(get_data().store, prospect_id, list_id)
    except KeyError as exc:
        raise HTTPException(404, 'Prospect is not on the watchlist') from exc


@router.delete('/watchlist/{prospect_id}')
def unwatch_prospect(prospect_id: str, list_id: str = 'prospects'):
    check_watchlist(list_id)
    from bball.research import watchlist
    watchlist.remove(get_data().store, prospect_id, list_id)
    return {'rows': watchlist.entries(get_data().store, list_id)}
