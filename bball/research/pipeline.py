"""Conservative FanGraphs-to-MLB Pipeline matching without fuzzy name guesses."""
import re

import pandas as pd
import requests

from bball.data import normalize_name
from bball.retrievers.pipeline import TEAMS, board_url, team_code


def birth_date(value):
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    try:
        if re.fullmatch(r'\d+(?:\.0+)?', text):
            return (pd.Timestamp('1899-12-30') + pd.Timedelta(days=float(text))).date().isoformat()
        return pd.Timestamp(text).date().isoformat()
    except (ValueError, OverflowError):
        return None


def mlbam_id(player, store, id_map=None):
    direct = player.get('mlbam_id')
    if direct is not None and pd.notna(direct):
        return int(direct)
    fg_id = player.get('IDfg')
    if fg_id is None or pd.isna(fg_id):
        match = re.search(r'/players/[^/]+/(\d+)', str(player.get('source_path', '')))
        fg_id = match[1] if match else None
    # Use the existing ID register if available; matching a report must not trigger
    # a separate full-register download.
    if id_map is not None:
        numeric = pd.to_numeric(fg_id, errors='coerce')
        return id_map.get(int(numeric)) if pd.notna(numeric) else None
    register = store.load('chadwick', 'register', 'all') if fg_id is not None else None
    if register is not None and {'IDfg', 'mlbam_id'} <= set(register.columns):
        ids = register.loc[pd.to_numeric(register.IDfg, errors='coerce') == pd.to_numeric(fg_id, errors='coerce'), 'mlbam_id'].dropna().unique()
        if len(ids) == 1:
            return int(ids[0])
    return None


def match_player(player, board, store, id_map=None):
    if board.empty:
        return None, 'not_found'
    id_ = mlbam_id(player, store, id_map)
    if id_ is not None:
        matches = board.loc[board.mlbam_id == id_]
        method = 'mlbam_id'
    else:
        matches = board.loc[board.Name.map(normalize_name) == normalize_name(str(player.get('Name', '')))]
        dob = birth_date(player.get('birth_date'))
        if dob:
            matches = matches.loc[matches.birth_date == dob]
            method = 'name_birth_date'
        else:
            team = team_code(player.get('Team'))
            if team not in TEAMS:
                return None, 'not_found'
            matches = matches.loc[matches.Team == team]
            method = 'name_organization'
    if len(matches) != 1:
        return None, 'ambiguous' if len(matches) > 1 else 'not_found'
    return matches.iloc[0].to_dict(), method


def report(data, player, season):
    team = team_code(player.get('Team'))
    groups = ['top100', *([TEAMS[team][1]] if team in TEAMS else [])]
    frames, fetched, errors = [], {}, []
    for group in groups:
        try:
            frame = data.pipeline_prospects(season, group)
            if not frame.empty:
                frames.append(frame)
            updated = data.store.updated_at('mlb', 'pipeline', f'{season}_{group}')
            fetched[group] = updated.isoformat() if updated else None
        except (ValueError, requests.RequestException) as exc:
            errors.append(exc)
    # Merge ranks by MLB ID, retaining the season-specific report and grade set together.
    merged = {}
    for frame in frames:
        for row in frame.to_dict('records'):
            old = merged.get(row['mlbam_id'])
            if old is None:
                merged[row['mlbam_id']] = row
            else:
                overall_rank, org_rank = old.get('overall_rank'), row.get('org_rank')
                if not old.get('scouting_report') and row.get('scouting_report'):
                    merged[row['mlbam_id']] = row
                merged[row['mlbam_id']]['overall_rank'] = overall_rank
                merged[row['mlbam_id']]['org_rank'] = org_rank
    matched, method = match_player(player, pd.DataFrame(merged.values()), data.store)
    if not matched and errors:
        raise ValueError('MLB Pipeline could not be loaded. Try again shortly.') from errors[0]
    return {'provider': 'mlb_pipeline', 'season': season,
            'status': ('available' if matched.get('scouting_report') else 'no_report') if matched else method,
            'match_method': method if matched else None, 'player': matched,
            'source_url': board_url(season), 'retrieved_at': fetched}


def grade_rows(data, players, season):
    """Batch grades: fetch each required board once, never one HTTP request per player."""
    from concurrent.futures import ThreadPoolExecutor
    groups = ['top100', *sorted({TEAMS[team_code(p.get('Team'))][1] for p in players
                                if team_code(p.get('Team')) in TEAMS})]
    def load(group):
        try:
            return group, data.pipeline_prospects(season, group), None
        except (ValueError, requests.RequestException) as exc:
            return group, pd.DataFrame(), str(exc)
    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded = {group: (frame, error) for group, frame, error in pool.map(load, groups)}
    register = data.store.load('chadwick', 'register', 'all')
    id_map = {}
    if register is not None and {'IDfg', 'mlbam_id'} <= set(register.columns):
        ids = register[['IDfg', 'mlbam_id']].apply(pd.to_numeric, errors='coerce').dropna().drop_duplicates()
        ids = ids.loc[~ids.IDfg.duplicated(keep=False)]
        id_map = {int(row.IDfg): int(row.mlbam_id) for row in ids.itertuples()}
    boards = {}
    result = {}
    for player in players:
        team = team_code(player.get('Team'))
        group = TEAMS[team][1] if team in TEAMS else None
        if group not in boards:
            frames = [loaded['top100'][0], *([loaded[group][0]] if group else [])]
            merged = {}
            for frame in frames:
                for row in frame.to_dict('records'):
                    previous = merged.get(row['mlbam_id'])
                    if previous:
                        row['overall_rank'] = previous.get('overall_rank')
                        if previous.get('scouting_report'):
                            row = {**previous, 'org_rank': row.get('org_rank')}
                    merged[row['mlbam_id']] = row
            boards[group] = pd.DataFrame(merged.values())
        matched, method = match_player(player, boards[group], data.store, id_map)
        failed = loaded['top100'][1] or (loaded[group][1] if group else None)
        result[str(player['prospect_id'])] = {
            'status': 'available' if matched else 'unavailable' if failed else method,
            'player': {key: matched.get(key) for key in ('mlbam_id', 'overall_grade', 'grades', 'overall_rank', 'org_rank', 'ETA')} if matched else None,
        }
    return result
