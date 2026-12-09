"""Cross-league analysis: run the same check over every league you are in.

Every public function takes ``leagues`` — the :meth:`Yahoo.list_leagues` frame (None →
fetched) — plus ``creds_file`` / ``season`` or an existing ``session``. A league that
fails is logged and skipped so one bad league never sinks the whole report.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
import requests

from .. import players as fp
from ..names import PITCHER_POSITIONS, is_pitcher, norm_name, player_role, position_set
from ..scoring import projection_rankings, resolve_data, season_rankings
from . import parsing as yp
from .client import Yahoo, YahooSession

if TYPE_CHECKING:
    from bball.data import BaseballData

log = logging.getLogger(__name__)

MLB_SCHEDULE_URL = 'https://statsapi.mlb.com/api/v1/schedule'
ALERT_COLUMNS = ['league', 'my_team', 'name', 'mlb_team', 'positions', 'status', 'slot', 'player_key']
AVAILABLE_COLUMNS = ['league', 'my_team', 'type', 'rank', 'name', 'team', 'positions', 'status',
                     'pct_owned', 'player_key']
UPGRADE_COLUMNS = ['league', 'my_team', 'available', 'avail_curr_score', 'avail_proj_score',
                   'avail_pct_owned', 'rostered', 'rostered_curr_score', 'rostered_proj_score',
                   'rostered_slot', 'curr_improvement', 'proj_improvement']
BAT_LINE = ['PA', 'HR', 'RBI', 'R', 'SB', 'AVG']
PIT_LINE = ['IP', 'W', 'SV', 'SO', 'ERA', 'WHIP']


# ── League iteration ──────────────────────────────────────────────────────────

def _clients(leagues: pd.DataFrame | None, creds_file: str | Path | None, season: int | None,
             session: YahooSession | None) -> Iterator[tuple[pd.Series, Yahoo]]:
    """Yield ``(league_row, fetched Yahoo)`` for each league, sharing one session."""
    session = session or YahooSession(creds_file)
    if leagues is None:
        leagues = Yahoo.list_leagues(season=season, session=session)
    for _, row in leagues.iterrows():
        try:
            yield row, Yahoo(season=season, session=session, league_key=row['league_key']).fetch()
        except Exception as e:
            log.warning('Skipping league %s: %s', row['name'], e)


def _each(leagues, creds_file, season, session, fn: Callable[[pd.Series, Yahoo], list]) -> list:
    """Concatenate ``fn(row, client)`` over all leagues, logging per-league failures."""
    out: list = []
    for row, yf in _clients(leagues, creds_file, season, session):
        try:
            out.extend(fn(row, yf))
        except Exception as e:
            log.warning('League check failed for %s: %s', row['name'], e)
    return out


def _tag(row: pd.Series) -> dict:
    return {'league': row['name'], 'my_team': row['team_name']}


def _frame(rows: list[dict], columns: list[str], sort: list[str] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=columns)
    return df.sort_values(sort).reset_index(drop=True) if sort and not df.empty else df


# ── Roster alerts ─────────────────────────────────────────────────────────────

def is_il_candidate(p: dict) -> bool:
    """Injured in real life but not in an IL slot."""
    return p['status'] in yp.INJURED_STATUSES and p['slot'] not in yp.IL_SLOTS


def is_dtd_starter(p: dict) -> bool:
    """Day-to-day but in an active slot."""
    return p['status'] == 'DTD' and p['slot'] not in yp.INACTIVE_SLOTS


def is_il_overflow(p: dict) -> bool:
    """In an IL/NA slot but no longer injured, suspended or in the minors."""
    return p['slot'] in yp.IL_SLOTS and p['status'] not in yp.UNAVAILABLE_STATUSES


def is_lineup_scratch(p: dict) -> bool:
    """Active-slot batter confirmed out of today's MLB lineup (Yahoo red X)."""
    return (p['slot'] not in yp.INACTIVE_SLOTS and not position_set(p['positions']) <= PITCHER_POSITIONS
            and p['is_starting'] == '0')


def _roster_alerts(leagues, creds_file, season, session, keep: Callable[[dict], bool],
                   starting_status: bool = False) -> list[dict]:
    def check(row, yf):
        roster = yf.roster_frame(starting_status=starting_status).to_dict('records')
        return [{**_tag(row), **p, 'mlb_team': p['team']} for p in roster if keep(p)]
    return _each(leagues, creds_file, season, session, check)


def il_candidates(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                  season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Players on the real-life IL who are not in an IL slot. Columns: ALERT_COLUMNS."""
    rows = _roster_alerts(leagues, creds_file, season, session, is_il_candidate)
    return _frame(rows, ALERT_COLUMNS, ['league', 'name'])


def dtd_candidates(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                   season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Day-to-day players in active slots. Columns: ALERT_COLUMNS."""
    rows = _roster_alerts(leagues, creds_file, season, session, is_dtd_starter)
    return _frame(rows, ALERT_COLUMNS, ['league', 'name'])


def il_overflow(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Healthy players stuck in IL/NA slots. Columns: ALERT_COLUMNS."""
    rows = _roster_alerts(leagues, creds_file, season, session, is_il_overflow)
    return _frame(rows, ALERT_COLUMNS, ['league', 'name'])


def lineup_scratches(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                     season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Active-slot batters confirmed not starting today.

    Columns: league, my_team, name, mlb_team, positions, slot, player_key.
    """
    rows = _roster_alerts(leagues, creds_file, season, session, is_lineup_scratch, starting_status=True)
    cols = [c for c in ALERT_COLUMNS if c != 'status']
    return _frame(rows, cols, ['league', 'name']).drop_duplicates(['league', 'name']).reset_index(drop=True)


def probable_pitchers(day: str | None = None) -> set[str]:
    """Normalized names of MLB probable starters on ``day`` (default today)."""
    resp = requests.get(MLB_SCHEDULE_URL, timeout=10, params={
        'sportId': 1, 'date': day or date.today().isoformat(), 'hydrate': 'probablePitcher'})
    resp.raise_for_status()
    return {norm_name(side['probablePitcher']['fullName'])
            for d in resp.json().get('dates', []) for g in d.get('games', [])
            for side in g.get('teams', {}).values() if side.get('probablePitcher', {}).get('fullName')}


def benched_starters(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                     season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Benched (BN) pitchers who are today's probable starters.

    Columns: ALERT_COLUMNS + probable (always True).
    """
    try:
        probables = probable_pitchers()
    except requests.RequestException as e:
        log.warning('MLB schedule fetch failed: %s', e)
        probables = set()

    def keep(p: dict) -> bool:
        return p['slot'] == 'BN' and is_pitcher(p['positions']) and norm_name(p['name']) in probables

    rows = [{**r, 'probable': True} for r in _roster_alerts(leagues, creds_file, season, session, keep)]
    return _frame(rows, [*ALERT_COLUMNS, 'probable'], ['league', 'name'])


def all_rosters(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                season: int | None = None, *, session: YahooSession | None = None) -> pd.DataFrame:
    """Wide roster table: one column per team name, index = slot label in lineup order
    (duplicates suffixed ``OF_1, OF_2``), values = player name (NaN if the slot is unused)."""
    rosters: dict[str, pd.Series] = {}
    for row, yf in _clients(leagues, creds_file, season, session):
        try:
            players = sorted(yf.roster.to_dict('records'), key=lambda p: yp.slot_sort_key(p['slot']))
            labels = yp.slot_labels([p['slot'] for p in players])
            rosters[row['team_name']] = pd.Series([p['name'] for p in players], index=labels)
        except Exception as e:
            log.warning('Roster failed for %s: %s', row['name'], e)
    if not rosters:
        return pd.DataFrame()
    wide = pd.DataFrame(rosters)
    return wide.reindex(sorted(wide.index, key=yp.slot_label_key))


def empty_slots(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                season: int | None = None, *, session: YahooSession | None = None) -> list[dict]:
    """Unfilled active roster slots: [{league, league_id, my_team, slot, empty_count, filled, expected}]."""
    def check(row, yf):
        return [{**_tag(row), 'league_id': row['league_id'], **s} for s in yf.empty_slots()]
    return _each(leagues, creds_file, season, session, check)


def all_matchup_scores(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                       season: int | None = None, *, session: YahooSession | None = None) -> list[dict]:
    """Current matchup per league: [{league, league_id, my_team, scoring_method, week, opponent,
    start, end, status, my_points, opp_points, stats: [{stat_id, name, sort_order, mine, theirs, winning}]}]."""
    def check(row, yf):
        m = yf.matchup_scores()
        return [{**_tag(row), 'league_id': row['league_id'], 'scoring_method': row['scoring_method'], **m}] if m else []
    return _each(leagues, creds_file, season, session, check)


# ── Auto-start ────────────────────────────────────────────────────────────────

def plan_sp_swaps(roster: list[dict]) -> list[tuple[dict, dict]]:
    """Pair SP-slotted pitchers not confirmed starting with benched, SP-eligible confirmed starters.

    ``roster`` rows need slot, positions, eligible_positions, is_starting. RP slots and
    batters are never touched; surplus bench starters are left alone.
    """
    pitchers = [p for p in roster if is_pitcher(p['positions'])]
    sit = [p for p in pitchers if p['slot'] == 'SP' and p['is_starting'] != '1']
    start = [p for p in pitchers if p['slot'] == 'BN' and p['is_starting'] == '1'
             and 'SP' in p['eligible_positions']]
    return list(zip(sit, start, strict=False))


def auto_start_pitchers(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                        season: int | None = None, days: int = 6, *,
                        session: YahooSession | None = None) -> list[dict]:
    """For each league and each of the next ``days`` days, swap benched confirmed starters into
    SP slots held by pitchers who are not starting.

    Returns one dict per attempted swap (or per failed day):
    {date, league, my_team, started, started_from, benched, benched_from, status ('ok'|'error'), error}.
    """
    days_ = [(date.today() + timedelta(days=d)).isoformat() for d in range(days)]
    results = []
    for row, yf in _clients(leagues, creds_file, season, session):
        base = {**_tag(row)}
        for day in days_:
            try:
                pairs = plan_sp_swaps(yf.roster_frame(day=day, starting_status=True).to_dict('records'))
            except Exception as e:
                log.warning('auto-start roster failed for %s [%s]: %s', row['name'], day, e)
                results.append({'date': day, **base, 'started': None, 'started_from': None,
                                'benched': None, 'benched_from': None, 'status': 'error', 'error': str(e)})
                continue
            for sit, start in pairs:
                rec = {'date': day, **base, 'started': start['name'], 'started_from': start['slot'],
                       'benched': sit['name'], 'benched_from': sit['slot'], 'status': 'ok', 'error': None}
                try:
                    yf.swap(sit['name'], start['name'], day)
                except Exception as e:
                    rec.update(status='error', error=str(e))
                    log.warning('Swap %s ↔ %s failed (%s %s): %s', start['name'], sit['name'], row['name'], day, e)
                results.append(rec)
    return results


# ── Available players ─────────────────────────────────────────────────────────

def _available_pool(yf: Yahoo, min_pct_owned: float) -> pd.DataFrame:
    """Claimable players (status=A, top 100 by % owned) plus players dropped recently who are
    still in their waiver window (Yahoo omits those from status=A)."""
    df = yf.players('A', count=100, sort='PO', out='percent_owned')
    seen = set(df['player_key'])
    try:
        pending = []
        for t in yf.recent_transactions(25):
            if t['status'] == 'successful':
                pending += [p['player_key'] for p in t['drops'] if p['player_key'] not in seen]
        pending = list(dict.fromkeys(pending))[:20]
        if pending:
            extra = yf.players(player_keys=pending, out='percent_owned,ownership')
            df = pd.concat([df, extra[extra['ownership_type'] != 'team']], ignore_index=True)
    except Exception as e:
        log.warning('Pending-waiver lookup failed for %s: %s', yf.league_key, e)
    df = df.sort_values('pct_owned', ascending=False, kind='stable')
    return df[df['pct_owned'] >= min_pct_owned].reset_index(drop=True)


def _top_available(row: pd.Series, yf: Yahoo, n: int, min_pct_owned: float) -> list[dict]:
    df = _available_pool(yf, min_pct_owned)
    pitcher = df['positions'].map(is_pitcher)
    rows = []
    for kind, part in (('batter', df[~pitcher]), ('pitcher', df[pitcher])):
        for rank, p in enumerate(part.head(n).to_dict('records'), 1):
            rows.append({**_tag(row), 'type': kind, 'rank': rank,
                         **{k: p[k] for k in ('name', 'team', 'positions', 'status', 'pct_owned', 'player_key')}})
    return rows


def top_available_all_leagues(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                              season: int | None = None, n: int = 3, min_pct_owned: float = 45, *,
                              session: YahooSession | None = None) -> pd.DataFrame:
    """Top ``n`` available batters and ``n`` pitchers per league by % owned (≥ ``min_pct_owned``).

    Columns: AVAILABLE_COLUMNS (type is 'batter'|'pitcher', rank is 1..n within type).
    """
    def check(row, yf):
        return _top_available(row, yf, n, min_pct_owned)
    return _frame(_each(leagues, creds_file, season, session, check), AVAILABLE_COLUMNS)


def _enrich(avail: pd.DataFrame, season: int, proj_system: str, d: BaseballData) -> pd.DataFrame:
    """Join current-season lines and ``proj_*`` projection lines by normalized name."""
    if avail.empty:
        return avail
    parts = []
    for kind, line, fg_kind in (('batter', BAT_LINE, 'bat'), ('pitcher', PIT_LINE, 'pit')):
        sub = avail[avail['type'] == kind]
        frames = [sub]
        try:
            current = d.batting(season) if kind == 'batter' else d.pitching(season)
            frames.append(fp.stat_lines(sub['name'], current, line))
        except Exception as e:  # season not started yet
            log.info('No %s %s stats: %s', season, kind, e)
        frames.append(fp.stat_lines(sub['name'], d.projections(fg_kind, proj_system), line, 'proj_'))
        parts.append(pd.concat(frames, axis=1))
    return pd.concat(parts, ignore_index=True)


def top_available_with_stats(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                             season: int | None = None, n: int = 5, proj_system: str = 'atc', *,
                             session: YahooSession | None = None,
                             data: BaseballData | None = None) -> pd.DataFrame:
    """:func:`top_available_all_leagues` plus current-season stats and ``proj_*`` projections.

    Batters get PA/HR/RBI/R/SB/AVG, pitchers IP/W/SV/SO/ERA/WHIP (current columns are
    omitted before the season has data).
    """
    season = season or date.today().year
    avail = top_available_all_leagues(leagues, creds_file, season, n, session=session)
    return _enrich(avail, season, proj_system, resolve_data(data))


def _score_lookup(rankings: pd.DataFrame) -> dict[tuple[str, str], float]:
    """``{(norm_name, 'batter'|'pitcher'): fantasy_score}`` (first/best row wins)."""
    out: dict[tuple[str, str], float] = {}
    for name, kind, score in rankings[['Name', 'player_type', 'fantasy_score']].itertuples(index=False):
        out.setdefault((norm_name(name), kind), score)
    return out


def find_upgrades(available: pd.DataFrame, rostered: pd.DataFrame,
                  curr: dict[tuple[str, str], float], proj: dict[tuple[str, str], float]) -> pd.DataFrame:
    """Pair available players with same-role rostered players they beat on current or projected score.

    ``available``: league, my_team, name, positions, pct_owned. ``rostered``: league, name,
    positions, slot. Keeps the best drop candidate per (league, available player).
    Returns UPGRADE_COLUMNS sorted by curr_improvement, proj_improvement desc.
    """
    def scores(name: str, positions: str) -> tuple[float | None, float | None]:
        key = (norm_name(name), 'pitcher' if is_pitcher(positions) else 'batter')
        return curr.get(key), proj.get(key)

    def diff(a, b):
        return a - b if a is not None and b is not None else None

    rows = []
    for av in available.to_dict('records'):
        a_curr, a_proj = scores(av['name'], av['positions'])
        if a_curr is None and a_proj is None:
            continue
        role = player_role(av['positions'])
        mates = rostered[(rostered['league'] == av['league'])
                         & (rostered['positions'].map(player_role) == role)]
        for rp in mates.to_dict('records'):
            r_curr, r_proj = scores(rp['name'], rp['positions'])
            better_now = a_curr is not None and (r_curr is None or a_curr > r_curr)
            better_proj = a_proj is not None and (r_proj is None or a_proj > r_proj)
            if better_now or better_proj:
                rows.append({
                    'league': av['league'], 'my_team': av['my_team'], 'available': av['name'],
                    'avail_curr_score': a_curr, 'avail_proj_score': a_proj, 'avail_pct_owned': av['pct_owned'],
                    'rostered': rp['name'], 'rostered_curr_score': r_curr, 'rostered_proj_score': r_proj,
                    'rostered_slot': rp['slot'], 'curr_improvement': diff(a_curr, r_curr),
                    'proj_improvement': diff(a_proj, r_proj),
                })
    df = pd.DataFrame(rows, columns=UPGRADE_COLUMNS)
    return (df.sort_values(['curr_improvement', 'proj_improvement'], ascending=False, na_position='last')
            .drop_duplicates(['league', 'available']).reset_index(drop=True))


def upgrade_candidates(leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                       season: int | None = None, n: int = 5, proj_system: str = 'steamerr', *,
                       session: YahooSession | None = None,
                       data: BaseballData | None = None) -> pd.DataFrame:
    """Available players who beat someone on your roster in roto z-score.

    Current scores rank this season's stats (min 1 PA / 1 IP); projected scores rank
    ``proj_system`` (falls back to 'atc' if unpublished, e.g. 'steamerr' preseason).
    IL/NA-slotted players are never drop candidates. Returns UPGRADE_COLUMNS.
    """
    season = season or date.today().year
    d = resolve_data(data)
    try:
        curr = _score_lookup(season_rankings(season, 'roto', d, min_pa=1, min_ip=1))
    except Exception as e:
        log.info('No current-season scores for %s: %s', season, e)
        curr = {}
    proj: dict[tuple[str, str], float] = {}
    for system in dict.fromkeys([proj_system, 'atc']):
        try:
            proj = _score_lookup(projection_rankings(system, 'roto', d, min_pa=0, min_ip=0))
            break
        except Exception as e:
            log.warning('%s projections unavailable: %s', system, e)

    available, rostered = [], []
    for row, yf in _clients(leagues, creds_file, season, session):
        try:
            available += _top_available(row, yf, n, 45)
            rostered += [{'league': row['name'], **p} for p in yf.roster.to_dict('records')
                         if p['slot'] not in yp.IL_SLOTS]
        except Exception as e:
            log.warning('Upgrade scan failed for %s: %s', row['name'], e)
    if not available or not rostered:
        return pd.DataFrame(columns=UPGRADE_COLUMNS)
    return find_upgrades(pd.DataFrame(available), pd.DataFrame(rostered), curr, proj)


# ── Single-league helpers built on BaseballData ───────────────────────────────

def available_with_projections(yf: Yahoo, mode: str = 'waivers', position: str | None = None,
                               proj_system: str = 'steamer', count: int = 50,
                               data: BaseballData | None = None) -> list[dict]:
    """Waiver (``mode='waivers'``) or free-agent (``'fa'``) list with projections attached.

    Each dict: name, team, positions, status, player_key, pct_owned, is_pitcher,
    projections ({stat: value}, see players.BAT_AVAIL_COLUMNS / PIT_AVAIL_COLUMNS).
    """
    df = yf.available('W' if mode == 'waivers' else 'FA', position, count)
    return fp.attach_projections(df, proj_system, data) if not df.empty else []


# ── Player lookup ─────────────────────────────────────────────────────────────

def search_players(query: str, leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                   season: int | None = None, count: int = 10, *,
                   session: YahooSession | None = None) -> list[dict]:
    """Typeahead: up to ``count`` players (name, team, positions, status, player_key, headshot_url)."""
    session = session or YahooSession(creds_file)
    if leagues is None:
        leagues = Yahoo.list_leagues(season=season, session=session)
    yf = Yahoo(season=season, session=session, league_key=leagues['league_key'].iloc[0])
    return yf.search(query, count).to_dict('records')


def _availability(row: pd.Series, own: dict) -> dict:
    if own['ownership_type'] == 'team':
        status = 'mine' if own['owner_team_name'] == row['team_name'] else 'owned'
        label = own['owner_team_name'] or 'Owned'
    elif own['ownership_type'] == 'waivers':
        status, label = 'waivers', 'Waivers'
    else:
        status, label = 'fa', 'Free Agent'
    return {'league_id': row['league_id'], 'league_name': row['name'], 'my_team': row['team_name'],
            'avail_status': status, 'label': label, 'available': status in ('fa', 'waivers')}


def player_profile(query: str, leagues: pd.DataFrame | None = None, creds_file: str | Path | None = None,
                   season: int | None = None, *, session: YahooSession | None = None,
                   data: BaseballData | None = None) -> dict:
    """Everything about one player across your leagues.

    Returns {player (search row), is_pitcher, fg_id, pct_owned (first league), availability:
    [{league_id, league_name, my_team, avail_status ('mine'|'owned'|'waivers'|'fa'), label,
    available}], current_stats, historical_stats: [{season, stats}], projections_by_system,
    composite_projection}. Raises LookupError if Yahoo finds no such player.
    """
    season = season or date.today().year
    session = session or YahooSession(creds_file)
    if leagues is None:
        leagues = Yahoo.list_leagues(season=season, session=session)
    clients = [(row, Yahoo(season=season, session=session, league_key=row['league_key']))
               for _, row in leagues.iterrows()]

    player = None
    for _, yf in clients:
        hits = yf.search(query, 1)
        if not hits.empty:
            player = hits.iloc[0].to_dict()
            break
    if player is None:
        raise LookupError(f'Player not found: {query!r}')
    pitcher = is_pitcher(player['positions'])

    availability, pct_owned = [], None
    for i, (row, yf) in enumerate(clients):
        try:
            own = yf.ownership(player['player_key'])
        except Exception as e:
            log.warning('Ownership lookup failed for %s: %s', row['name'], e)
            own = {'ownership_type': 'unknown', 'owner_team_name': None, 'pct_owned': None}
        availability.append(_availability(row, own))
        if i == 0:
            pct_owned = own['pct_owned']

    d = resolve_data(data)
    fg_id, history = fp.stat_history(player['name'], pitcher, season, d)
    current = next((h['stats'] for h in history if h['season'] == season), {})
    by_system = fp.projections_by_system(player['name'], pitcher, data=d)
    cols = fp.PIT_PROJ_COLUMNS if pitcher else fp.BAT_PROJ_COLUMNS
    return {
        'player': player,
        'is_pitcher': pitcher,
        'fg_id': fg_id,
        'pct_owned': pct_owned,
        'availability': availability,
        'current_stats': current,
        'historical_stats': [h for h in history if h['season'] != season],
        'projections_by_system': by_system,
        'composite_projection': fp.composite_projection(by_system, cols),
    }
