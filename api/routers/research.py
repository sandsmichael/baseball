"""Research: player search/profiles, FanGraphs + Statcast leaderboards, team boards, standings."""
from datetime import date
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from bball import config
from bball.research import profile
from bball.retrievers import fangraphs, savant

from ..projections import LABELS, projection_table
from ..stat_scales import Scale, scale_table
from ..deps import get_data
from ..serializers import clean, col, series_dict, table

router = APIRouter(prefix='/api/research', tags=['research'])

Kind = Literal['batting', 'pitching']
Group = Literal['standard', 'advanced', 'batted_ball', 'plate_discipline', 'statcast', 'value', 'velocity', 'pitch_quality']

BATTED_BALL = ['GB/FB', 'LD%', 'GB%', 'FB%', 'IFFB%', 'HR/FB', 'Pull%', 'Cent%', 'Oppo%', 'Soft%', 'Med%', 'Hard%']
PLATE_DISCIPLINE = ['O-Swing%', 'Z-Swing%', 'Swing%', 'O-Contact%', 'Z-Contact%', 'Contact%', 'Zone%',
                    'F-Strike%', 'SwStr%', 'CStr%', 'C+SwStr%']


# Curated FanGraphs columns per (kind, group). Identity columns are prepended by _fg_columns.
FG_GROUPS: dict[str, dict[str, list[str]]] = {
    'batting': {
        'standard': ['Age', 'G', 'PA', 'AB', 'H', '1B', '2B', '3B', 'HR', 'R', 'RBI', 'BB', 'SO', 'HBP', 'SB', 'CS',
                     'AVG', 'OBP', 'SLG', 'OPS'],
        'advanced': ['PA', 'BB%', 'K%', 'BB/K', 'AVG', 'OBP', 'SLG', 'OPS', 'ISO', 'BABIP', 'Spd', 'wOBA', 'wRC',
                     'wRAA', 'wRC+', 'BaseRunning', 'Offense', 'Defense', 'WAR'],
        'batted_ball': ['PA', *BATTED_BALL],
        'plate_discipline': ['PA', *PLATE_DISCIPLINE],
        'statcast': ['PA', 'Events', 'EV', 'EV90', 'maxEV', 'LA', 'Barrels', 'Barrel%', 'HardHit', 'HardHit%',
                     'xAVG', 'xSLG', 'xwOBA', 'wOBA', 'AvgBatSpeed'],
        'value': ['PA', 'Batting', 'BaseRunning', 'Fielding', 'Positional', 'wLeague', 'Replacement', 'RAR', 'WAR',
                  'Dollars', 'WPA', 'RE24', 'Clutch'],
    },
    'pitching': {
        'standard': ['Age', 'W', 'L', 'ERA', 'G', 'GS', 'CG', 'ShO', 'SV', 'HLD', 'BS', 'IP', 'TBF', 'H', 'R', 'ER',
                     'HR', 'BB', 'HBP', 'SO', 'WHIP'],
        'advanced': ['IP', 'K/9', 'BB/9', 'K/BB', 'HR/9', 'K%', 'BB%', 'K-BB%', 'AVG', 'WHIP', 'BABIP', 'LOB%',
                     'ERA-', 'FIP-', 'xFIP-', 'ERA', 'FIP', 'xFIP', 'SIERA'],
        'batted_ball': ['IP', *BATTED_BALL],
        'plate_discipline': ['IP', *PLATE_DISCIPLINE],
        'statcast': ['IP', 'Events', 'EV', 'EV90', 'maxEV', 'LA', 'Barrels', 'Barrel%', 'HardHit', 'HardHit%',
                     'ERA', 'xERA', 'FBv', 'sp_stuff', 'sp_location', 'sp_pitching'],
        'velocity': ['IP', 'FBv', 'SLv', 'CTv', 'CBv', 'CHv', 'SFv', 'KNv'],
        'pitch_quality': ['IP', 'sp_stuff', 'sp_location', 'sp_pitching', *[f'sp_{metric}_{pitch}' for pitch in ('FF', 'SI', 'FC', 'SL', 'CU', 'KC', 'CH', 'FS', 'FO') for metric in ('s', 'l', 'p')]],
        'value': ['IP', 'RA9-Wins', 'LOB-Wins', 'BIP-Wins', 'RAR', 'WAR', 'Dollars', 'WPA', 'RE24', 'Clutch'],
    },
}
COL_FORMATS = {'IP': 'dec1', 'ERA-': 'int', 'FIP-': 'int', 'xFIP-': 'int', 'wRC+': 'int', 'wRC': 'dec1',
               'sp_stuff': 'int', 'sp_location': 'int', 'sp_pitching': 'int', 'Spd': 'dec1', 'LA': 'dec1',
               'Dollars': 'dec1'}

PLAYER_ID_COLS = ['IDfg', 'mlbam_id']

# Savant boards (merged by BaseballData.statcast_*). Values ending in % are 0-100 on Savant and
# are rescaled to fractions so `pct` always means a 0-1 fraction.
STATCAST_COLUMNS = {
    'batting': [
        ('team', 'Team'), ('pa', 'PA'), ('bip', 'BIP'), ('ba', 'AVG'), ('est_ba', 'xBA'), ('slg', 'SLG'),
        ('est_slg', 'xSLG'), ('woba', 'wOBA'), ('est_woba', 'xwOBA'), ('avg_hit_speed', 'EV'),
        ('max_hit_speed', 'maxEV'), ('ev95percent', 'HardHit%'), ('avg_hit_angle', 'LA'),
        ('anglesweetspotpercent', 'SweetSpot%'), ('barrels', 'Barrels'), ('brl_percent', 'Barrel%'),
        ('brl_pa', 'Brl/PA%'), ('sprint_speed', 'Sprint'), ('avg_bat_speed', 'Bat Speed'),
        ('swing_length', 'Swing Len'), ('squared_up_per_swing', 'SqUp/Sw%'), ('blast_per_swing', 'Blast/Sw%'),
        ('whiff_per_swing', 'Whiff%'),
    ],
    'pitching': [
        ('pa', 'PA'), ('bip', 'BIP'), ('ba', 'AVG'), ('est_ba', 'xBA'), ('slg', 'SLG'), ('est_slg', 'xSLG'),
        ('woba', 'wOBA'), ('est_woba', 'xwOBA'), ('era', 'ERA'), ('xera', 'xERA'), ('avg_hit_speed', 'EV'),
        ('ev95percent', 'HardHit%'), ('brl_percent', 'Barrel%'), ('anglesweetspotpercent', 'SweetSpot%'),
        *[(f'{pitch}_avg_{metric}', f'{pitch.upper()} {label}') for pitch in ('ff', 'si', 'fc', 'sl', 'st', 'cu', 'sv', 'ch', 'fs', 'kn') for metric, label in [('speed', 'mph'), ('spin', 'rpm')]],
    ],
}
SAVANT_PCT_0_100 = {'ev95percent', 'anglesweetspotpercent', 'brl_percent', 'brl_pa'}
SAVANT_FORMATS = {'pa': 'int', 'bip': 'int', 'barrels': 'int', 'ff_avg_spin': 'int', 'sl_avg_spin': 'int',
                  'st_avg_spin': 'int', 'cu_avg_spin': 'int', 'ch_avg_spin': 'int', 'team': 'str',
                  'squared_up_per_swing': 'pct', 'blast_per_swing': 'pct', 'whiff_per_swing': 'pct',
                  **{c: 'pct' for c in SAVANT_PCT_0_100}}

PROFILE_BATTING = ['Season', 'Team', 'Age', 'G', 'PA', 'HR', 'R', 'RBI', 'SB', 'BB%', 'K%', 'ISO', 'BABIP', 'AVG',
                   'OBP', 'SLG', 'OPS', 'wOBA', 'wRC+', 'Offense', 'Defense', 'Batting', 'BaseRunning',
                   'Fielding', 'Positional', 'Replacement', 'wLeague', 'RAR', 'WAR']
PROFILE_PITCHING = ['Season', 'Team', 'Age', 'W', 'L', 'SV', 'G', 'GS', 'IP', 'K%', 'BB%', 'K/9', 'BB/9', 'HR/9', 'BABIP',
                    'LOB%', 'GB%', 'SO', 'BB', 'WHIP', 'ERA', 'FIP', 'xFIP', 'WAR']
PROFILE_PROJ = {'bat': ['Team', 'G', 'PA', 'HR', 'R', 'RBI', 'SB', 'AVG', 'OBP', 'SLG', 'wOBA', 'wRC+', 'WAR'],
                'pit': ['Team', 'G', 'GS', 'IP', 'W', 'SV', 'SO', 'ERA', 'WHIP', 'FIP', 'K/9', 'BB/9', 'WAR']}


def default_season() -> int:
    """Current season once it is underway (April+), else the last completed one."""
    return config.CURRENT_SEASON if date.today().month >= 4 else config.CURRENT_SEASON - 1


def _meta(keys: list[str]) -> list[dict]:
    labels = {f'{pitch}v': f'{pitch} mph' for pitch in ('FB', 'SL', 'CT', 'CB', 'CH', 'SF', 'KN')}
    labels.update({f'sp_{metric}_{pitch}': f'{pitch} {label}' for pitch in ('FF', 'SI', 'FC', 'SL', 'CU', 'KC', 'CH', 'FS', 'FO') for metric, label in [('s', 'Stuff+'), ('l', 'Location+'), ('p', 'Pitching+')]})
    return [col(k, labels.get(k, LABELS.get(k)), 'int' if k.startswith('sp_') else COL_FORMATS.get(k)) for k in keys]


def _fg_columns(kind: str, group: str, team: bool = False) -> list[dict]:
    if group not in FG_GROUPS[kind]:
        raise HTTPException(422, 'This stat group is available for pitching only')
    if team:  # player-summed G / Age are meaningless for teams
        cols = [c for c in FG_GROUPS[kind][group] if c not in ('G', 'Age')]
        return _meta(['Team', *cols, *(['WAR'] if 'WAR' not in cols else [])])
    return _meta(['Name', 'Team', *FG_GROUPS[kind][group]])


def _sort(df: pd.DataFrame) -> pd.DataFrame:
    key = next((c for c in ('WAR', 'PA', 'IP') if c in df.columns), None)
    return df.sort_values(key, ascending=False, kind='stable') if key and not df.empty else df


def _team_games(bat: pd.DataFrame) -> int:
    """Approximate team games played: the most games any batter appeared in."""
    return int(bat['G'].max()) if not bat.empty else 162


def _check_season(season: int, first: int) -> None:
    if not first <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, f'season must be between {first} and {config.CURRENT_SEASON}')


@router.get('/seasons')
def seasons():
    return {'first': fangraphs.FIRST_SEASON, 'last': config.CURRENT_SEASON, 'default': default_season(),
            'current': config.CURRENT_SEASON, 'statcast_first': savant.FIRST_SEASON}


@router.get('/players/search')
def search_players(q: str = Query(..., min_length=2), limit: int = Query(10, ge=1, le=50)):
    hits = get_data().search_players(q, limit)
    out = []
    for r in hits.to_dict('records'):
        first, last = (int(r[k]) if pd.notna(r[k]) else None for k in ('first_season', 'last_season'))
        out.append({'id': int(r['IDfg']) if pd.notna(r['IDfg']) else None,
                    'mlbam_id': int(r['mlbam_id']) if pd.notna(r['mlbam_id']) else None,
                    'name': r['Name'], 'first_season': first, 'last_season': last,
                    'years': f'{first}-{last}' if first and last else None})
    return {'players': out}


@router.get('/players/{player_id}/stats-history')
def player_stats_history(player_id: int):
    from ..player_history import response
    data = get_data()
    try:
        player = data._resolve(player_id)
    except KeyError as exc:
        raise HTTPException(404, 'Player not found') from exc
    mlbam_id = player.get('mlbam_id')
    return response(data, None if pd.isna(mlbam_id) else mlbam_id)


@router.get('/players/{player_id}/release')
def player_release(player_id: int, season: int = Query(..., ge=1871, le=config.CURRENT_SEASON)):
    from ..player_release import release
    try:
        return clean(release(get_data(), player_id, season))
    except KeyError as exc:
        raise HTTPException(404, 'Player not found') from exc


@router.get('/players/{player_id}/visuals')
def player_visuals(player_id: int, season: int = Query(..., ge=1871, le=config.CURRENT_SEASON), kind: Kind = 'pitching'):
    from ..player_visuals import visuals
    try:
        return clean(visuals(get_data(), player_id, season, kind))
    except KeyError as exc:
        raise HTTPException(404, 'Player not found') from exc


@router.get('/players/{player_id}')
def player(player_id: int, system: str = Query('steamer', description='projection system'), scale: Scale = 'raw'):
    """Profile by FanGraphs id (IDfg) or MLBAM id."""
    try:
        p = profile(player_id, get_data(), projection_system=system)
    except KeyError as e:
        raise HTTPException(404, f'No player with id {player_id}') from e
    bat, pit = (_sort_seasons(p[k]) for k in ('batting', 'pitching'))
    if 'OPS' not in bat and {'OBP', 'SLG'} <= set(bat.columns):
        bat = bat.assign(OPS=bat['OBP'] + bat['SLG'])
    sc_bat, sc_pit = (_savant(p[k]) for k in ('statcast_batting', 'statcast_pitching'))
    result = {
        'name': p['name'],
        'ids': series_dict(p['ids']),
        'bio': series_dict(p['bio']),
        'career': series_dict({k: series_dict(v) for k, v in p['career'].items()}),
        'batting': table(bat, _meta(PROFILE_BATTING), PLAYER_ID_COLS),
        'pitching': table(pit, _meta(PROFILE_PITCHING), PLAYER_ID_COLS),
        'statcast_batting': table(_sort_seasons(sc_bat), _savant_columns('batting', season=True)),
        'statcast_pitching': table(_sort_seasons(sc_pit), _savant_columns('pitching', season=True)),
        'projections': {
            'system': system,
            **{kind: table(df, _meta(PROFILE_PROJ[kind])) for kind, df in p['projections'].items()},
        },
    }
    if scale != 'raw':
        d = get_data()
        pools = {}
        for kind in ('batting', 'pitching'):
            original = result[kind]
            parts = []
            for row in original['rows']:
                year = int(row['Season'])
                pool, _ = d.season_snapshot(kind, year)
                bat_pool = pool if kind == 'batting' else d.season_snapshot('batting', year)[0]
                if kind == 'batting' and 'OPS' not in pool and {'OBP', 'SLG'} <= set(pool.columns):
                    pool = pool.assign(OPS=pool['OBP'] + pool['SLG'])
                threshold = round(3.1 * _team_games(bat_pool)) if kind == 'batting' else _team_games(bat_pool)
                workload = 'PA' if kind == 'batting' else 'IP'
                pool = pool[pool[workload] >= threshold] if workload in pool else pool.iloc[:0]
                pools[kind, year] = pool
                parts.append(scale_table({**original, 'rows': [row]}, pool, scale))
            result[kind] = {**original, 'columns': parts[0]['columns'] if parts else original['columns'], 'rows': [part['rows'][0] for part in parts]}
            key = 'statcast_' + kind
            original = result[key]
            parts = []
            for row in original['rows']:
                year = int(row['Season'])
                sc = _savant(d.statcast_batting(year) if kind == 'batting' else d.statcast_pitching(year))
                eligible = pools.get((kind, year), pd.DataFrame())
                id_key = next((k for k in PLAYER_ID_COLS if k in sc and k in eligible), None)
                sc = sc[sc[id_key].isin(eligible[id_key])] if id_key else sc.iloc[:0]
                parts.append(scale_table({**original, 'rows': [row]}, sc, scale))
            result[key] = {**original, 'columns': parts[0]['columns'] if parts else original['columns'], 'rows': [part['rows'][0] for part in parts]}
        for kind in ('bat', 'pit'):
            if not result['projections'][kind]['rows']:
                continue
            result['projections'][kind] = scale_table(result['projections'][kind], _sort(d.projections(kind, system)).head(500), scale)
    return result



def _sort_seasons(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values('Season') if not df.empty and 'Season' in df.columns else df


@router.get('/projections')
def projections(kind: Literal['bat', 'pit'] = 'bat', system: str = 'atc', season: int | None = None, scale: Scale = 'raw'):
    """Source projection stats without calculated fantasy values."""
    return projection_table(kind, system, season, scale)


def _leaderboard_population(kind, season, min_pa, min_ip):
    season = season or default_season()
    _check_season(season, fangraphs.FIRST_SEASON)
    d = get_data()
    df, refreshing = d.season_snapshot(kind, season)
    if kind == 'batting':
        threshold = min_pa if min_pa is not None else round(3.1 * _team_games(df))
        df = df[df['PA'] >= threshold] if not df.empty else df
        qual = {'min_pa': threshold}
    else:
        if min_ip is None:
            bat, batting_refreshing = d.season_snapshot('batting', season)
            refreshing = refreshing or batting_refreshing
            threshold = _team_games(bat)
        else:
            threshold = min_ip
        df = df[df['IP'] >= threshold] if not df.empty else df
        qual = {'min_ip': threshold}
    df = _sort(df)
    return df, season, refreshing, qual


@router.get('/leaderboards/{kind}')
def leaderboard(kind: Kind, season: int | None = None, group: Group = 'standard',
                min_pa: float | None = Query(None, ge=0, description='batting; default qualified (3.1 PA/team game)'),
                min_ip: float | None = Query(None, ge=0, description='pitching; default qualified (1 IP/team game)'),
                limit: int | None = Query(None, ge=1), scale: Scale = 'raw'):
    if group not in FG_GROUPS[kind]:
        raise HTTPException(422, 'This stat group is available for pitching only')
    df, season, refreshing, qual = _leaderboard_population(kind, season, min_pa, min_ip)
    population = df
    if limit:
        df = df.head(limit)
    return scale_table(table(df, _fg_columns(kind, group), [*PLAYER_ID_COLS, 'WAR'],
                 season=season, group=group, refreshing=refreshing, **qual), population, scale)


@router.get('/teams')
def teams(season: int | None = None, kind: Kind = 'batting', group: Group = 'standard'):
    season = season or default_season()
    _check_season(season, fangraphs.FIRST_SEASON)
    d = get_data()
    df = d.team_batting(season) if kind == 'batting' else d.team_pitching(season)
    return table(_sort(df), _fg_columns(kind, group, team=True), ['teamid'], season=season, kind=kind, group=group)


def _savant(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    for c in SAVANT_PCT_0_100 & set(df.columns):
        df[c] = df[c] / 100
    return df


def _savant_columns(kind: str, season: bool = False) -> list[dict]:
    lead = [col('Season', 'Season', 'int')] if season else [col('Name', 'Name', 'str')]
    return [*lead, *(col(k, label, ('int' if k.endswith('_avg_spin') else SAVANT_FORMATS.get(k))) for k, label in STATCAST_COLUMNS[kind])]


@router.get('/pitch-arsenal')
def pitch_arsenal(season: int | None = None, pitch_type: str | None = Query(None, pattern='^[A-Z]{2}$'),
                  min_pitches: int = Query(100, ge=0)):
    from ..pitch_arsenal import arsenal
    season = season or default_season()
    _check_season(season, savant.FIRST_SEASON)
    return arsenal(get_data(), season, pitch_type, min_pitches)


@router.get('/statcast/{kind}')
def statcast(kind: Kind, season: int | None = None, min_pa: int = Query(0, ge=0)):
    """Merged Baseball Savant boards (expected stats, exit velo, sprint speed / spin, velo), 2015+."""
    season = season or default_season()
    _check_season(season, savant.FIRST_SEASON)
    d = get_data()
    df = _savant(d.statcast_batting(season) if kind == 'batting' else d.statcast_pitching(season))
    if min_pa and 'pa' in df.columns:
        df = df[df['pa'] >= min_pa]
    if 'pa' in df.columns:
        df = df.sort_values('pa', ascending=False, kind='stable')
    return table(df, _savant_columns(kind), ['mlbam_id'], season=season)


STANDINGS_COLUMNS = [col('team', 'Team', 'str'), col('abbrev', 'Abbr', 'str'), col('W'), col('L'),
                     col('pct', 'Pct', 'rate'), col('GB'), col('WCGB'), col('RS'), col('RA'),
                     col('run_diff', 'Diff', 'int'), col('clinched', 'Clinched', 'str')]


@router.get('/standings')
def standings(season: int | None = None):
    """MLB regular-season standings; rows carry league / division / division_rank for grouping."""
    season = season or default_season()
    _check_season(season, 1901)
    df = get_data().standings(season)
    if not df.empty:
        df = df.sort_values(['league', 'division', 'division_rank'])
    return table(df, STANDINGS_COLUMNS, ['team_id', 'league', 'division', 'division_rank'], season=season)



def distribution_rows(df: pd.DataFrame, columns: list[dict]) -> list[dict]:
    """Unweighted, ascending quantiles of finite player values; missing values stay missing."""
    rows = []
    for column in columns:
        key = column['key']
        if column['format'] == 'str' or key in ('Season', 'season', 'Year', 'year') or key not in df:
            continue
        values = pd.to_numeric(df[key], errors='coerce').replace([float('inf'), float('-inf')], float('nan')).dropna()
        quantiles = values.quantile([.1, .25, .5, .75, .9])
        rows.append({'stat': key, 'label': column['label'],
                     'format': 'dec1' if column['format'] == 'int' else column['format'],
                     'count': len(values),
                     **{name: clean(value) for name, value in zip(('p10', 'p25', 'median', 'p75', 'p90'), quantiles)},
                     'mean': clean(values.mean())})
    return rows


@router.get('/percentiles/{kind}')
def percentiles(kind: Kind, season: int | None = None, group: Group | Literal['projections'] = 'standard',
                min_pa: float | None = Query(None, ge=0), min_ip: float | None = Query(None, ge=0),
                system: str = 'atc'):
    if group == 'projections':
        source = projection_table('bat' if kind == 'batting' else 'pit', system, limit=None)
        df = pd.DataFrame(source['rows'])
        unit = 'PA' if kind == 'batting' else 'IP'
        threshold = (min_pa if kind == 'batting' else min_ip) or 0
        if not df.empty:
            df = df[pd.to_numeric(df[unit], errors='coerce') >= threshold] if unit in df else df.iloc[:0]
        columns = source['columns']
        meta = {'seasons': source['seasons'], 'system': system, 'refreshing': source['refreshing'],
                'min_pa' if kind == 'batting' else 'min_ip': threshold}
    else:
        df, season, refreshing, qual = _leaderboard_population(kind, season, min_pa, min_ip)
        columns = _fg_columns(kind, group)
        meta = {'season': season, 'refreshing': refreshing, **qual}
    return {'rows': distribution_rows(df, columns), 'population': len(df), 'kind': kind, 'group': group, **meta}
