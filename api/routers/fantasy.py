"""Yahoo fantasy: league list, cross-league dashboard, per-league reads and actions, player lookup.

Reads are TTL-cached and return ``cached_age`` (seconds); ``?refresh=true`` bypasses the cache. Every route requires
Yahoo credentials and returns 503 without them.
"""
import logging
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from bball.fantasy.yahoo import leagues as yl

from .. import cache as c
from ..cache import cache
from ..deps import SEASON, YahooUnavailable, get_data, leagues_df, require_yahoo, yahoo_client, yahoo_session
from ..schemas import AddRequest, DropRequest, MoveRequest, PlayerRequest, SwapRequest, TradeRequest
from ..serializers import clean, records

log = logging.getLogger(__name__)
router = APIRouter(prefix='/api/fantasy', tags=['fantasy'], dependencies=[Depends(require_yahoo)])

DEFAULT_PROJ_SYSTEM = 'steamerr'


def _cached(field: str, key: str, ttl: float, compute: Callable[[], Any], refresh: bool) -> dict:
    value, age = cache.fetch(key, ttl, compute, refresh)
    return {field: value, 'cached_age': age}


def _ctx() -> dict:
    """Common kwargs for bball.fantasy.yahoo.leagues functions."""
    return {'leagues': leagues_df(), 'season': SEASON, 'session': yahoo_session()}


# ── Leagues ───────────────────────────────────────────────────────────────────

@router.get('/leagues')
def list_leagues(refresh: bool = False):
    df = leagues_df(refresh)
    return {'leagues': records(df), 'cached_age': cache.age('leagues')}


# ── Dashboard (all leagues) ───────────────────────────────────────────────────

def _wide_rosters() -> dict:
    df = yl.all_rosters(**_ctx())
    teams = {team: {str(slot): clean(name) for slot, name in df[team].items()} for team in df.columns}
    return {'teams': teams, 'slots': [str(s) for s in df.index]}


@router.get('/dashboard/rosters')
def dashboard_rosters(refresh: bool = False):
    return _cached('rosters', 'all_rosters', c.TTL_ALL_ROSTERS, _wide_rosters, refresh)


def _alerts(fn) -> Callable[[], list]:
    return lambda: records(fn(**_ctx()))


@router.get('/dashboard/il-candidates')
def il_candidates(refresh: bool = False):
    return _cached('candidates', 'il_candidates', c.TTL_IL, _alerts(yl.il_candidates), refresh)


@router.get('/dashboard/dtd-candidates')
def dtd_candidates(refresh: bool = False):
    return _cached('candidates', 'dtd_candidates', c.TTL_DTD, _alerts(yl.dtd_candidates), refresh)


@router.get('/dashboard/il-overflow')
def il_overflow(refresh: bool = False):
    return _cached('candidates', 'il_overflow', c.TTL_IL, _alerts(yl.il_overflow), refresh)


@router.get('/dashboard/benched-starters')
def benched_starters(refresh: bool = False):
    return _cached('candidates', 'benched_starters', c.TTL_DTD, _alerts(yl.benched_starters), refresh)


@router.get('/dashboard/lineup-scratches')
def lineup_scratches(refresh: bool = False):
    return _cached('candidates', 'lineup_scratches', c.TTL_DTD, _alerts(yl.lineup_scratches), refresh)


@router.get('/dashboard/top-available')
def top_available(n: int = Query(5, ge=1, le=20), refresh: bool = False):
    return _cached('players', f'top_available_{n}', c.TTL_TOP_AVAIL,
                   lambda: records(yl.top_available_all_leagues(n=n, **_ctx())), refresh)


@router.get('/dashboard/top-available-with-stats')
def top_available_with_stats(n: int = Query(5, ge=1, le=20), refresh: bool = False):
    return _cached('players', f'top_available_stats_{n}', c.TTL_TOP_STATS,
                   lambda: records(yl.top_available_with_stats(n=n, data=get_data(), **_ctx())), refresh)


@router.get('/dashboard/empty-slots')
def empty_slots(refresh: bool = False):
    return _cached('empty_slots', 'empty_slots', c.TTL_EMPTY_SLOTS,
                   lambda: [clean(r) for r in yl.empty_slots(**_ctx())], refresh)


@router.get('/dashboard/matchup-scores')
def matchup_scores(refresh: bool = False):
    return _cached('matchups', 'matchup_scores', c.TTL_MATCHUP_SCORES,
                   lambda: [clean(r) for r in yl.all_matchup_scores(**_ctx())], refresh)


@router.post('/dashboard/auto-start-pitchers')
def auto_start_pitchers(days: int = Query(6, ge=1, le=14)):
    results = [clean(r) for r in yl.auto_start_pitchers(days=days, **_ctx())]
    if any(r['status'] == 'ok' for r in results):
        _invalidate_all_rosters()
    return {'results': results, 'total': len(results)}


@router.get('/dashboard/upgrades')
def upgrades(n: int = Query(5, ge=1, le=20), proj_system: str = DEFAULT_PROJ_SYSTEM, refresh: bool = False):
    return _cached('upgrades', f'upgrades_{n}_{proj_system}', c.TTL_UPGRADES,
                   lambda: records(yl.upgrade_candidates(n=n, proj_system=proj_system, data=get_data(), **_ctx())),
                   refresh)


# ── Per league: reads ─────────────────────────────────────────────────────────

@router.get('/leagues/{league_id}/roster')
def roster(league_id: str, refresh: bool = False):
    return _cached('roster', f'roster:{league_id}', c.TTL_ROSTER,
                   lambda: records(yahoo_client(league_id).roster), refresh)


@router.get('/leagues/{league_id}/matchup')
def matchup(league_id: str, refresh: bool = False):
    return _cached('matchup', f'matchup:{league_id}', c.TTL_MATCHUP,
                   lambda: clean(yahoo_client(league_id).matchup), refresh)


@router.get('/leagues/{league_id}/opponent-roster')
def opponent_roster(league_id: str, refresh: bool = False):
    return _cached('roster', f'opp_roster:{league_id}', c.TTL_MATCHUP,
                   lambda: records(yahoo_client(league_id).opponent_roster), refresh)


@router.get('/leagues/{league_id}/standings')
def standings(league_id: str, refresh: bool = False):
    return _cached('standings', f'standings:{league_id}', c.TTL_STANDINGS,
                   lambda: records(yahoo_client(league_id).standings), refresh)


@router.get('/leagues/{league_id}/waivers')
def waivers(league_id: str, position: str | None = None, count: int = Query(50, ge=1, le=500),
            refresh: bool = False):
    return _cached('players', f'waivers:{league_id}:{position}:{count}', c.TTL_WAIVERS,
                   lambda: records(yahoo_client(league_id).waivers(position=position, count=count)), refresh)


@router.get('/leagues/{league_id}/free-agents')
def free_agents(league_id: str, position: str | None = None, count: int = Query(50, ge=1, le=500),
                refresh: bool = False):
    return _cached('players', f'fa:{league_id}:{position}:{count}', c.TTL_WAIVERS,
                   lambda: records(yahoo_client(league_id).free_agents(position=position, count=count)), refresh)


@router.get('/leagues/{league_id}/search')
def search(league_id: str, q: str = Query(..., min_length=2)):
    return {'players': records(yahoo_client(league_id).search(q))}


@router.get('/leagues/{league_id}/available-with-projections')
def available_with_projections(league_id: str, mode: str = Query('waivers', pattern='^(waivers|fa)$'),
                               position: str | None = None, proj_system: str = 'steamer',
                               count: int = Query(50, ge=1, le=200), refresh: bool = False):
    def compute():
        rows = yl.available_with_projections(yahoo_client(league_id), mode, position, proj_system, count,
                                             data=get_data())
        return [clean(r) for r in rows]
    return _cached('players', f'avail_proj:{league_id}:{mode}:{position}:{proj_system}:{count}',
                   c.TTL_WAIVERS, compute, refresh)


@router.get('/leagues/{league_id}/transactions')
def transactions(league_id: str, refresh: bool = False):
    return _cached('transactions', f'transactions:{league_id}', c.TTL_TRANSACTIONS,
                   lambda: clean(yahoo_client(league_id).transactions()), refresh)


@router.get('/leagues/{league_id}/adp')
def league_adp(league_id: str, n: int = Query(300, ge=1, le=500), refresh: bool = False):
    return _cached('players', f'adp_records:{league_id}:{n}', c.TTL_ADP,
                   lambda: records(yahoo_client(league_id).adp(n=n)), refresh)


# ── Per league: actions (Playwright / API writes) ─────────────────────────────

def _invalidate_all_rosters() -> None:
    cache.invalidate('all_rosters', 'il_candidates', 'dtd_candidates', 'il_overflow', 'benched_starters',
                     'lineup_scratches', 'empty_slots')
    cache.invalidate_prefix('roster:')


def _invalidate_roster(league_id: str) -> None:
    cache.invalidate(f'roster:{league_id}', f'opp_roster:{league_id}', 'all_rosters', 'il_candidates',
                     'dtd_candidates', 'il_overflow', 'benched_starters', 'lineup_scratches', 'empty_slots')
    for prefix in ('waivers', 'fa', 'avail_proj', 'transactions'):
        cache.invalidate_prefix(f'{prefix}:{league_id}')


def _act(league_id: str, fn: Callable, message: str, invalidate: bool = True):
    """Run a mutation; ``{success, message}`` (500 with the error message on failure)."""
    try:
        fn(yahoo_client(league_id))
    except YahooUnavailable:
        raise
    except Exception as e:
        log.warning('Action failed in league %s: %s', league_id, e)
        return JSONResponse(status_code=500, content={'success': False, 'message': str(e)})
    if invalidate:
        _invalidate_roster(league_id)
    return {'success': True, 'message': message}


@router.post('/leagues/{league_id}/add')
def add(league_id: str, body: AddRequest):
    msg = f'Added {body.player}' + (f', dropped {body.drop}' if body.drop else '')
    return _act(league_id, lambda yf: yf.add(body.player, drop=body.drop, faab=body.faab), msg)


@router.post('/leagues/{league_id}/drop')
def drop(league_id: str, body: DropRequest):
    return _act(league_id, lambda yf: yf.drop(body.player), f'Dropped {body.player}')


@router.post('/leagues/{league_id}/trade')
def trade(league_id: str, body: TradeRequest):
    return _act(league_id, lambda yf: yf.trade(body.give, body.receive, body.team),
                f'Trade proposal sent to {body.team}', invalidate=False)


@router.post('/leagues/{league_id}/move')
def move(league_id: str, body: MoveRequest):
    return _act(league_id, lambda yf: yf.move(body.player, body.position, body.date),
                f'Moved {body.player} to {body.position}')


@router.post('/leagues/{league_id}/bench')
def bench(league_id: str, body: PlayerRequest):
    return _act(league_id, lambda yf: yf.bench(body.player), f'Benched {body.player}')


@router.post('/leagues/{league_id}/start')
def start(league_id: str, body: PlayerRequest):
    return _act(league_id, lambda yf: yf.start(body.player), f'Started {body.player}')


@router.post('/leagues/{league_id}/il')
def il(league_id: str, body: PlayerRequest):
    return _act(league_id, lambda yf: yf.il(body.player), f'Moved {body.player} to IL')


@router.post('/leagues/{league_id}/swap')
def swap(league_id: str, body: SwapRequest):
    return _act(league_id, lambda yf: yf.swap(body.player1, body.player2),
                f'Swapped {body.player1} ↔ {body.player2}')


# ── Players (cross-league) ────────────────────────────────────────────────────

@router.get('/players/autocomplete')
def autocomplete(q: str = Query(..., min_length=1)):
    return {'players': clean(yl.search_players(q, count=10, **_ctx()))}


@router.get('/players/lookup')
def lookup(q: str = Query(..., min_length=2)):
    """Availability across your leagues, FanGraphs history and projections by system."""
    try:
        return clean(yl.player_profile(q, data=get_data(), **_ctx()))
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
