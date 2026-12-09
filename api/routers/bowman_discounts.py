"""WAR-qualified universe and persisted Bowman numbered autograph market comparisons."""
from datetime import UTC, datetime, timedelta
import time
import json

import pandas as pd
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from bball.collectables import bowman_discounts as market, prospect_review, rookie_review, cosmic_prices, cards, market_history as history
from bball.collectables.ebay import Ebay, EbayAccessError, EbayError
from ..deps import get_data
from ..serializers import records
from .research import leaderboard
from .collectables import auction_ending_soon
from .player_cards import check_hours

router = APIRouter(prefix='/api/collectables/bowman-discounts', tags=['collectables'])
_sold_retry_at = 0


class LogoConfirmation(BaseModel):
    item_id: str
    image_url: str
    confirmed: bool


@router.post('/{player_id}/rc-logo')
def confirm_logo(player_id: str, confirmation: LogoConfirmation, season: int, hours: int = 0, sale_days: int = 90, last_sales: int = 0, value_basis: str = "database"):
    check_sale_filters(sale_days, last_sales, value_basis)
    check_hours(hours)
    store = get_data().store
    with market.database(store) as db:
        saved = db.execute('SELECT snapshot FROM scans WHERE player_id=? AND season=?', (player_id, season)).fetchone()
        snapshot = json.loads(saved[0]) if saved else None
        row = next((r for r in snapshot['rows'] if r['item_id'] == confirmation.item_id), None) if snapshot else None
        if not row or row.get('card_type') != 'topps-rookie':
            raise HTTPException(404, 'Topps listing not found in saved scan.')
        if not confirmation.image_url or row.get('image_url') != confirmation.image_url:
            raise HTTPException(409, 'Listing image changed; reload before confirming its RC logo.')
        evidence = {**confirmation.model_dump(), 'reviewed_at': datetime.now(UTC).isoformat(), 'method': 'user_image_confirmation'}
        db.execute('INSERT INTO rc_logo_reviews VALUES (?, ?) ON CONFLICT(item_id) DO UPDATE SET payload=excluded.payload',
                   (confirmation.item_id, json.dumps(evidence)))
    return player_view(store, season, player_id, hours, sale_days, last_sales, value_basis)


def players(season=None):
    selected = {}
    for kind, count in [('batting', 200), ('pitching', 75)]:
        board = leaderboard(kind, season=season, group='value', min_pa=0, min_ip=0, limit=None, scale='raw')
        season = board['season']
        frame = pd.DataFrame(board['rows'])
        if frame.empty:
            continue
        frame['WAR'] = pd.to_numeric(frame['WAR'], errors='coerce')
        frame = frame.dropna(subset=['IDfg', 'Name', 'WAR']).sort_values(['WAR', 'IDfg'], ascending=[False, True]).drop_duplicates('IDfg').head(count)
        for rank, row in enumerate(records(frame), 1):
            key = str(int(row['IDfg']))
            selected.setdefault(key, dict(prospect_id=key, Name=row['Name'], Team=row.get('Team'), WAR=row['WAR'], leaderboard_kind=kind, overall_rank=rank))
            selected[key][f'{kind}_rank'] = rank
    return season, list(selected.values())


def visible(snapshot, hours):
    now = datetime.now(UTC)
    return {**snapshot, 'rows': [row for row in snapshot['rows'] if row.get('grade', cards.parse_title(row.get('title', ''))['grade']) in (9, 10) and auction_ending_soon(row, now, hours)],
            'valuations': [v for v in snapshot.get('valuations', []) if v.get('grade') in (9, 10)]}


def check_sale_filters(days, last, basis):
    if days not in (0, 30, 90) or last not in (0, 5, 10, 15) or basis != 'database':
        raise HTTPException(422, 'Sales window: 0/30/90 days; sample: 0/5/10/15; basis: database (verified eBay sales).')


def player_view(store, season, player_id, hours, sale_days, last_sales, value_basis):
    snapshots = history.overlay(store, market.read_all(store, season))
    snapshot = snapshots[player_id]
    # Older tests/imports may not carry a player object; preserve their saved reviews.
    if snapshot.get('player'):
        snapshot = history.valuated(snapshot, history.query_sales(store, player_id), sale_days, last_sales, value_basis)
    return visible(snapshot, hours)


@router.get('/collection-status')
def collection_status():
    return history.status(get_data().store)


class PSASource(BaseModel):
    url: str
    item_id: str | None = None
    player_id: str | None = None
    season: int | None = None


@router.post('/psa-sources')
def register_psa(source: PSASource):
    raise HTTPException(410, 'This query uses only verified sales from the eBay workflow.')


@router.get('')
def board(season: int | None = None, hours: int = 0, sale_days: int = 90, last_sales: int = 0, value_basis: str = 'database'):
    check_hours(hours)
    check_sale_filters(sale_days, last_sales, value_basis)
    season, rows = players(season)
    store = get_data().store
    stored = history.overlay(store, market.read_all(store, season))
    sales = history.query_sales(store)
    results = []
    for row in rows:
        pid = row['prospect_id']
        snapshot = history.valuated(stored[pid], sales.get(pid, []), sale_days, last_sales, value_basis) if pid in stored else None
        results.append({**row, 'scan': visible(snapshot, hours) if snapshot else None})
    return dict(season=season, rows=results, collection=history.status(store))


@router.post('/{player_id}/scan')
def scan(player_id: str, season: int | None = None, hours: int = 0, refresh: bool = False, sale_days: int = 90, last_sales: int = 0, value_basis: str = "database", import_completed: bool = True):
    global _sold_retry_at
    check_sale_filters(sale_days, last_sales, value_basis)
    check_hours(hours)
    season, universe = players(season)
    player = next((row for row in universe if row['prospect_id'] == player_id), None)
    if player is None:
        raise HTTPException(404, 'Player is outside the top 200 batting / top 75 pitching WAR universe.')
    store = get_data().store
    previous = market.read_all(store, season).get(player_id)
    version = 'bowman-topps-ebay-250-299-499-v3'
    checked = previous.get('completed_searches', {}) if previous else {}
    if previous and not checked and previous.get('auction_search_complete'):
        checked = {'bowman-first': previous['fetched_at']}
    if previous and previous.get('valuation_version') != version:
        checked = {}
    def fresh(timestamp):
        return timestamp and datetime.now(UTC) - datetime.fromisoformat(timestamp) < timedelta(hours=6)
    if previous and previous.get('valuation_version') == version and not refresh and all(fresh(checked.get(key)) for key in ('bowman-first', 'topps-rookie')):
        return player_view(store, season, player_id, hours, sale_days, last_sales, value_basis)
    cached = []
    if previous:
        with market.database(store) as db:
            cached = [json.loads(row[0]) for row in db.execute(
                'SELECT payload FROM observations WHERE player_id=? AND source=? AND as_of=?',
                (player_id, 'active', previous['fetched_at']))]
    name = prospect_review.normalize(player['Name'])
    queries = {
        'bowman-first': f'{name} Bowman (auto,autos,autograph,autographs,autographed) (250,299,499)',
        'topps-rookie': f'{name} Topps (rookie,RC) (auto,autos,autograph,autographs,autographed) (250,299,499)',
    }
    ebay = Ebay()
    active, search_errors = [], []
    for scope, query in queries.items():
        old = [row for row in cached if row.get('_query_scope', 'bowman-first') == scope]
        if not refresh and fresh(checked.get(scope)):
            active.extend(old)
            continue
        try:
            raw = records(ebay.search(query, buying='auction', sort='ending', aspects={'Sport': 'Baseball'}, limit=10000))
            active.extend({**row, '_query_scope': scope} for row in raw)
            checked[scope] = datetime.now(UTC).isoformat()
        except (EbayError, requests.RequestException):
            active.extend(old)
            search_errors.append(f'{scope}: live search unavailable; any saved listings are retained')
    reference = rookie_review.year_reference(player_id, player['Name'])
    for row in active:
        title = row.get('title', '')
        if (market.topps_candidate(title, player['Name']) and cosmic_prices.serial_number(title) in (250, 299, 499)
                and cards.parse_title(title)['grader'] == 'PSA' and prospect_review.listing_year(row) is None):
            try:
                row['specifics'] = ebay.item(row['item_id']).get('specifics', {})
            except (EbayError, requests.RequestException, ValueError, KeyError):
                pass  # Retain the listing with its year check unverified.
    query = f'{name} (Bowman,Topps) (auto,autos,autograph,autographs,autographed) (250,299,499)'
    sold = []
    sold_status = 'unavailable'
    if import_completed and time.monotonic() >= _sold_retry_at:
        try:
            sold = records(ebay.sold(query, aspects={'Sport': 'Baseball'}, limit=200))
            sold_status = 'available'
        except EbayAccessError:
            _sold_retry_at = time.monotonic() + 3600
        except (EbayError, requests.RequestException):
            sold_status = 'temporary_error'
    # Every confirmed sale is permanent; provider lookback windows never delete history.
    imported = sold
    history.import_sales(store, player_id, imported)
    sold = history.query_sales(store, player_id)
    now = datetime.now(UTC)
    result = {**market.evaluate(player['Name'], active, sold, now, rookie_reference=reference), 'player': player, 'season': season,
              'auction_search_complete': not search_errors, 'completed_searches': checked, 'search_errors': search_errors, 'valuation_version': version, 'fetched_at': now.isoformat(), 'sold_status': sold_status, 'sold_observations': sold,
              'possibly_truncated': len(active) >= 10000 or len(sold) >= 200}
    history.track(store, player_id, season, result['rows'], result['fetched_at'])
    market.save(store, player_id, season, result, [('active', r) for r in active] + [('sold', r) for r in sold])
    return player_view(store, season, player_id, hours, sale_days, last_sales, value_basis)
