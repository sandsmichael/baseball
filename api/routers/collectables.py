"""Live eBay searches. Credentials stay on the server."""
from statistics import median
from collections import Counter
from math import isfinite
from datetime import UTC, datetime
from typing import Literal

import re
import requests
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from bball.collectables import cards, cosmic_prices, prospect_review, prospect_prices, watchlist_review
from bball.collectables.ebay import Ebay, EbayAccessError, EbayError
from ..serializers import records

router = APIRouter(prefix='/api/collectables', tags=['collectables'])


@router.get('/search')
def search(mode: Literal['live'] = 'live', q: str = Query('', max_length=100),
           buying: Literal['auction', 'fixed'] | None = None,
           min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
           grader: Literal['PSA', 'SGC', 'BGS'] | None = None,
           grade: float | None = Query(None, ge=1, le=10),
           sort: Literal['best', 'price', '-price', 'ending', 'newest'] = 'best',
           limit: int = Query(50, ge=1, le=100)):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, 'Minimum price must not exceed maximum price.')
    try:
        rows = records(Ebay().search(q.strip() or None, aspects={"Sport": "Baseball"},
                                    buying=buying, min_price=min_price,
                                    max_price=max_price, grader=grader, grade=grade, sort=sort, limit=limit))
    except EbayAccessError as exc:
        raise HTTPException(503, 'Live eBay access is unavailable. Check server credentials and production approval.') from exc
    except (EbayError, requests.RequestException) as exc:
        raise HTTPException(502, 'eBay could not complete this search. Please try again.') from exc
    return {'mode': mode, 'rows': rows, 'fetched_at': datetime.now(UTC).isoformat()}


class QueueScan(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)

    q: str = Field(min_length=1, max_length=100)
    expected_value: float | None = Field(None, gt=0, le=10000000)
    max_price: float | None = Field(None, ge=0, le=10000000)
    min_discount: float = Field(20, ge=0, le=100)
    mode: Literal['live'] = 'live'
    condition: str = Field('query', pattern=r'^(query|ungraded|PSA (10|[1-9]))$')


@router.post('/queue/scan')
def scan_queue_item(item: QueueScan):
    """Search a card type and compare delivered prices with user-entered USD targets."""
    limit = 10000  # Browse's accessible result window; never claim exhaustive coverage.
    filters, condition = queue_condition(item)
    try:
        rows = records(Ebay().search(item.q, aspects={'Sport': 'Baseball'}, limit=limit, **filters))
    except EbayAccessError as exc:
        raise HTTPException(503, 'Live eBay access is unavailable. Check server credentials and production approval.') from exc
    except (EbayError, requests.RequestException) as exc:
        raise HTTPException(502, 'eBay could not complete this scan. Please try again.') from exc
    for row in rows:
        row.update(watchlist_review.review_listing(row, item.q, matches_condition(row, filters)))
        total = (round(row['price'] + row['shipping'], 2)
                 if row.get('currency') == 'USD' and row.get('price') is not None
                 and row.get('shipping') is not None else None)
        discount = ((item.expected_value - total) / item.expected_value * 100
                    if total is not None and item.expected_value is not None else None)
        qualifies = (total is not None and (item.max_price is not None or item.expected_value is not None)
                     and (item.max_price is None or total <= item.max_price)
                     and (discount is None or discount + 1e-9 >= item.min_discount))
        row.update(delivered_price=total, discount_pct=discount,
                   deal=bool(qualifies), auction_candidate=bool(qualifies and row.get('format') == 'auction'))
    rows.sort(key=lambda row: (not row['deal'], row['delivered_price'] if row['delivered_price'] is not None else float('inf')))
    return {'rows': rows, 'mode': item.mode, 'fetched_at': datetime.now(UTC).isoformat(),
            'possibly_truncated': len(rows) >= limit, 'limit': limit}


def queue_condition(item: QueueScan) -> tuple[dict, str]:
    parsed = cards.parse_title(item.q)
    grade = (parsed['grade'] if item.condition == 'query' and parsed['grader'] == 'PSA'
             else float(item.condition[4:]) if item.condition.startswith('PSA ') else None)
    if grade is not None and grade != int(grade):
        raise HTTPException(422, 'Choose a whole-number PSA grade from 1 to 10.')
    return ({'graded': True, 'grader': 'PSA', 'grade': grade}, f'PSA {grade:g}') if grade else ({'graded': False}, 'ungraded')


def matches_condition(row: dict, filters: dict) -> bool:
    parsed = cards.parse_title(row.get('title', ''))
    grader = row.get('grader') or parsed['grader']
    grade = row.get('grade') or parsed['grade']
    if filters['graded']:
        return grader == 'PSA' and grade == filters['grade']
    return not grader and not cards.grader_code(row.get('title', ''))


@router.post('/queue/value')
def value_queue_item(item: QueueScan):
    """Estimate a single condition's value, without changing the user's fair value."""
    filters, condition = queue_condition(item)
    source = 'sold'
    note = 'Median recent sold price; shipping and tax excluded.'
    try:
        ebay = Ebay()
        try:
            rows = records(ebay.sold(item.q, aspects={'Sport': 'Baseball'}, limit=200, **filters))
        except (EbayError, requests.RequestException):
            rows = []
        if len(valuation_prices(rows, filters, 'sold')) < 3:
            source = 'asking'
            note = 'Insufficient accessible sold comps. Median active asking price plus known shipping; not confirmed sales. Tax excluded.'
            rows = records(ebay.search(item.q, aspects={'Sport': 'Baseball'}, buying='fixed', limit=200, **filters))
        prices = valuation_prices(rows, filters, source)
    except (EbayError, requests.RequestException):
        prices = []
        note = 'Comparable prices could not be retrieved. Try refreshing the estimate.'
    return {'value': round(median(prices), 2) if len(prices) >= 3 else None,
            'currency': 'USD', 'source': source, 'count': len(prices), 'condition': condition,
            'estimated_at': datetime.now(UTC).isoformat(), 'note': note,
            'status': 'estimated' if len(prices) >= 3 else 'unavailable'}


def valuation_prices(rows: list[dict], filters: dict, source: str) -> list[float]:
    prices = []
    seen = set()
    for row in rows:
        if row.get('item_id') in seen or row.get('currency') != 'USD' or not matches_condition(row, filters):
            continue
        seen.add(row.get('item_id'))
        if row.get('lot') or cards.parse_title(row.get('title', ''))['lot']:
            continue
        if source == 'sold':
            price = row.get('sold_price')
        else:
            if row.get('format') != 'fixed' or row.get('price') is None or row.get('shipping') is None:
                continue
            price = row['price'] + row['shipping']
        if price is not None and isfinite(price) and price > 0:
            prices.append(price)
    return prices


def prospect_board(season: int | None):
    from bball import config
    from ..deps import get_data
    season = season or config.CURRENT_SEASON
    if not 2020 <= season <= config.CURRENT_SEASON:
        raise HTTPException(422, 'Invalid prospect season')
    try:
        board = get_data().prospects(season)
    except (ValueError, requests.RequestException) as exc:
        raise HTTPException(502, 'FanGraphs prospect rankings are unavailable.') from exc
    if not board.empty:
        board = board.reindex(columns=['prospect_id', 'Name', 'Team', 'Pos', 'FV', 'overall_rank', 'org_rank', 'scouting_report', 'source_path',
                                      'Hit', 'Game', 'Raw', 'Spd', 'Fld', 'FB', 'SL', 'CB', 'CH', 'SPL', 'CT', 'CMD']).copy()
        for rank in ('overall_rank', 'org_rank'):
            board[rank] = pd.to_numeric(board[rank], errors='coerce').where(lambda values: values > 0)
        board = board.dropna(subset=['Name', 'prospect_id']).drop_duplicates('prospect_id')
    return season, board


def top_prospects(season: int | None):
    season, board = prospect_board(season)
    if not board.empty:
        has_team = board['Team'].fillna('').astype(str).str.strip().ne('')
        eligible = board['overall_rank'].between(1, 250) | (has_team & board['org_rank'].between(1, 25))
        board = board.loc[eligible].sort_values(['overall_rank', 'Team', 'org_rank'], na_position='last', kind='stable')
    return season, board


@router.get('/prospect-cards')
def prospect_card_players(season: int | None = None):
    from bball.retrievers.prospects import board_url
    season, board = top_prospects(season)
    from ..deps import get_data
    stored = prospect_prices.read_all(get_data().store, season)
    rows = records(board)
    for row in rows:
        ref = prospect_review.year_reference(row['prospect_id'], row['Name'])
        row['median_499'] = stored.get(str(row['prospect_id']))
        row['first_bowman_year'] = ref.get('year') if ref else None
    return {'season': season, 'source_url': board_url(season), 'rows': rows}


def matches_bowman_auto_refractor(title: str, name: str) -> bool:
    return prospect_review.candidate(title, name)


@router.get('/prospect-cards/{prospect_id}/history')
def prospect_card_history(prospect_id: str, query_id: Literal['top-prospects', 'fv45'] = 'top-prospects',
                          hours: int = 24):
    if hours not in (0, 6, 12, 24, 48, 120):
        raise HTTPException(422, 'hours must be 0 (no limit), 6, 12, 24, 48, or 120 (5 days)')
    if query_id == 'fv45':
        return {'prospect_id': prospect_id, 'rows': [], 'legacy_observations': 0, 'tracking_enabled': False}
    from ..deps import get_data
    history = prospect_prices.read_history(get_data().store, prospect_id)
    rows = [row for row in history if row.get('selection_version') == prospect_prices.SELECTION_VERSION]
    return {'prospect_id': prospect_id, 'rows': rows, 'legacy_observations': len(history) - len(rows)}


@router.get('/prospect-cards/{prospect_id}')
def prospect_card_search(prospect_id: str, season: int | None = None):
    season, board = top_prospects(season)
    match = board[board['prospect_id'].astype(str) == prospect_id] if not board.empty else board
    if match.empty:
        raise HTTPException(404, 'Player is not in the FanGraphs overall top 250 or an organization’s top 25 for this season.')
    return scan_prospect_cards(records(match)[0], season)


def scan_prospect_cards(player: dict, season: int, auctions_only: bool = False, hours: int = 24):
    prospect_id = str(player['prospect_id'])
    name = player['Name']
    reference = prospect_review.year_reference(prospect_id, name)
    search_name = prospect_review.normalize(name)
    query = f'{search_name} Bowman (1st,first) (auto,autos,autograph,autographs,autographed)'
    query += ' (refractor,refractors,xfractor,superfractor)'
    try:
        ebay = Ebay()
        filters = {'buying': 'auction', 'sort': 'ending'} if auctions_only else {}
        if auctions_only and hours:
            filters['ending_within_hours'] = hours
        raw = records(ebay.search(query, aspects={'Sport': 'Baseball'}, limit=10000, **filters))
    except EbayAccessError as exc:
        raise HTTPException(503, 'Live eBay access is unavailable. Check server credentials and production approval.') from exc
    except (EbayError, requests.RequestException) as exc:
        raise HTTPException(502, 'eBay could not complete this player search. Please retry.') from exc
    now = datetime.now(UTC)
    unique = {row['item_id']: row for row in raw if row.get('item_id')
              and (not auctions_only or auction_ending_soon(row, now, hours))}
    accepted = []
    counts = Counter()
    reasons = Counter()
    for row in unique.values():
        if not matches_bowman_auto_refractor(row.get('title', ''), name):
            counts['rejected'] += 1
            reason = ('Listing says in person' if prospect_review.in_person(row.get('title', ''))
                      else 'Title must identify the player, 1st Bowman, and auto or autograph')
            reasons[reason] += 1
            continue
        serial = cosmic_prices.serial_number(row.get('title', ''))
        if auctions_only and (serial not in (499, 299, 250, 99) or not re.search(r'\b(?:refractors?|xfractor|superfractor)\b', row.get('title', ''), re.I)
                              or re.search(r'\b(?:non|not|no)[ -]*refractor\b', row.get('title', ''), re.I)):
            counts['rejected'] += 1
            reasons['Title must identify a refractor numbered /499, /299, /250, or /99'] += 1
            continue
        item = dict(row)
        # Only fetch item details to recover a missing year. No metadata gate.
        if reference and reference.get('year') and prospect_review.title_year(row.get('title', '')) is None:
            try:
                detail = ebay.item(row['item_id'])
                item['specifics'] = detail.get('specifics', {})
                item['description'] = detail.get('description', '')
            except (EbayError, requests.RequestException, ValueError, KeyError):
                counts['unavailable'] += 1
        review = prospect_review.review_listing(item, name, reference)
        counts[review['status']] += 1
        reasons.update(review['reasons'])
        if review['status'] == 'passed':
            counts['unverified'] += not review['year_verified']
            accepted.append({**row, **({'serial': serial} if auctions_only else {}), 'review': review, 'is_499': prospect_prices.is_499(row.get('title', '')),
                             'price_grade': prospect_prices.grade_bucket(row)})
    from ..deps import get_data
    fetched_at = datetime.now(UTC).isoformat()
    pricing = None
    if auctions_only:
        now = datetime.now(UTC)
        accepted = [row for row in accepted if auction_ending_soon(row, now, hours)]
        accepted.sort(key=lambda row: datetime.fromisoformat(row['end_time'].replace('Z', '+00:00')))
    if not auctions_only:
        pricing = prospect_prices.summarize(accepted, fetched_at, len(raw) >= 10000)
        pricing['query_key'] = 'top-prospects'
        prospect_prices.save(get_data().store, prospect_id, season, pricing)
    return {'rows': accepted, 'player': player, 'season': season, 'median_499': pricing,
            'expected_year': reference.get('year') if reference else None,
            'review_summary': {'candidates': len(unique), 'passed': counts['passed'],
                               'rejected': counts['rejected'], 'unverified': counts['unverified'],
                               'unavailable': counts['unavailable'],
                               'reasons': dict(reasons)},
            'possibly_truncated': len(raw) >= 10000, 'fetched_at': fetched_at}



def auction_ending_soon(row: dict, now: datetime, hours: int = 24) -> bool:
    if row.get('format') != 'auction' or not row.get('end_time'):
        return False
    try:
        end = datetime.fromisoformat(str(row['end_time']).replace('Z', '+00:00'))
        return end.tzinfo is not None and (end - now).total_seconds() > 0 and (hours == 0 or (end - now).total_seconds() < hours * 3600)
    except (ValueError, TypeError):
        return False


def auction_prospects(season: int | None):
    season, board = prospect_board(season)
    if not board.empty:
        fv = pd.to_numeric(board['FV'].astype('string').str.strip().str.extract(r'^(\d+(?:\.\d+)?)\+?$', expand=False), errors='coerce')
        board = board.loc[fv.ge(40).fillna(False)].sort_values(['overall_rank', 'Team', 'org_rank'], na_position='last', kind='stable')
    return season, board


@router.get('/prospect-auctions')
def prospect_auction_players(season: int | None = None, hours: int = 24):
    if hours not in (0, 6, 12, 24, 48, 120):
        raise HTTPException(422, 'hours must be 0 (no limit), 6, 12, 24, 48, or 120 (5 days)')
    from bball.retrievers.prospects import board_url
    season, board = auction_prospects(season)
    return {'season': season, 'source_url': board_url(season), 'rows': records(board)}


@router.get('/prospect-auctions/{prospect_id}')
def prospect_auction_search(prospect_id: str, season: int | None = None, hours: int = Query(24)):
    if hours not in (0, 6, 12, 24, 48, 120):
        raise HTTPException(422, 'hours must be 0 (no limit), 6, 12, 24, 48, or 120 (5 days)')
    season, board = auction_prospects(season)
    match = board[board['prospect_id'].astype(str) == prospect_id] if not board.empty else board
    if match.empty:
        raise HTTPException(404, 'Player is not an active FV 40+ prospect for this season.')
    return scan_prospect_cards(records(match)[0], season, auctions_only=True, hours=hours)
