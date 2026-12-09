"""Broad watched-player card searches and Topps rookie refractor auctions."""
from datetime import UTC, datetime
import re
from collections import Counter

import requests
from fastapi import APIRouter, HTTPException

from bball.collectables import cards, prospect_prices, prospect_review, cosmic_prices, rookie_review
from bball.collectables.ebay import Ebay, EbayAccessError, EbayError
from bball.research import watchlist
from ..deps import get_data
from ..serializers import records
from . import cosmic
from .collectables import auction_ending_soon

MLB_AUCTION_SERIALS = (499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1)

router = APIRouter(prefix='/api/collectables', tags=['collectables'])


def watched_players(list_id: str = 'all'):
    store = get_data().store
    lists = watchlist.lists(store)
    if list_id != 'all':
        lists = [item for item in lists if item['id'] == list_id]
        if not lists:
            raise HTTPException(404, 'Watchlist not found.')
    selected = {}
    for item in lists:
        for entry in watchlist.entries(store, item['id']):
            player_id = entry['prospect_id']
            if player_id not in selected or entry['saved_at'] > selected[player_id]['saved_at']:
                snapshot = watchlist.read(store, player_id, item['id'])
                selected[player_id] = {**snapshot['player'], **entry}
    return sorted(selected.values(), key=lambda row: (row.get('Name') or '').casefold())


def player_matches(title: str, name: str) -> bool:
    words = set(prospect_review.normalize(title).split())
    names = set(prospect_review.normalize(name).split())
    return bool(names) and names <= words


def topps_matches(title: str, name: str) -> bool:
    text = prospect_review.normalize(title)
    words = set(text.split())
    return (player_matches(title, name) and 'topps' in words
            and bool(words & {'rookie', 'rc'})
            and prospect_review.autograph_mark(title) and not prospect_review.in_person(title)
            and bool(words & {'refractor', 'refractors', 'xfractor', 'superfractor'})
            and not re.search(r'\b(non|not|no)\s*(rc|rookie|refractor|refractors|xfractor|superfractor)\b|\brookie\s+cup\b', text)
            and not cards.parse_title(title)['lot'])


def bowman_matches(title: str, name: str) -> bool:
    text = prospect_review.normalize(title)
    return (prospect_review.candidate(title, name)
            and bool(re.search(r'\b(refractors?|xfractor|superfractor)\b', text))
            and not re.search(r'\b(non|not|no)\s*(refractors?|xfractor|superfractor)\b|\b(reprint|replica|custom|facsimile|digital)\b', text)
            and not cards.parse_title(title)['lot'])


def scan(player: dict, hours: int | None = None, bowman: bool = False):
    auction = hours is not None
    reference = (prospect_review if bowman else rookie_review).year_reference(player['prospect_id'], player['Name']) if auction else None
    query = prospect_review.normalize(player['Name'])
    if auction:
        query += (' Bowman (1st,first) (auto,autos,autograph,autographs,autographed) (refractor,refractors,xfractor,superfractor)' if bowman
                  else ' Topps (rookie,RC) (auto,autos,autograph,autographs,autographed) (refractor,refractors,xfractor,superfractor)')
    try:
        ebay = Ebay()
        raw = records(ebay.search(query, aspects={'Sport': 'Baseball'}, limit=10000,
                                   **({'buying': 'auction', 'sort': 'ending'} if auction else {})))
    except EbayAccessError as exc:
        raise HTTPException(503, 'Live eBay access is unavailable.') from exc
    except (EbayError, requests.RequestException) as exc:
        raise HTTPException(502, 'eBay could not complete this player search. Please retry.') from exc
    now = datetime.now(UTC)
    unique = {row['item_id']: row for row in raw if row.get('item_id')}
    accepted = []
    reasons = Counter()
    unavailable = 0
    for row in unique.values():
        title = row.get('title', '')
        if not player_matches(title, player['Name']):
            continue
        if auction and (not (bowman_matches if bowman else topps_matches)(title, player['Name']) or not auction_ending_soon(row, now, hours)):
            continue
        if not auction:
            if row.get('format') == 'auction' and not auction_ending_soon(row, now, 0):
                continue
            if row.get('end_time'):
                try:
                    if datetime.fromisoformat(row['end_time'].replace('Z', '+00:00')) <= now:
                        continue
                except (ValueError, TypeError):
                    continue
        serial = cosmic_prices.serial_number(title)
        if auction and serial not in MLB_AUCTION_SERIALS:
            reasons['Supported numbered refractor required'] += 1
            continue
        item = dict(row)
        if auction and reference and prospect_review.title_year(title) is None:
            try:
                item['specifics'] = ebay.item(row['item_id']).get('specifics', {})
            except (EbayError, requests.RequestException, ValueError, KeyError):
                unavailable += 1
        review = prospect_review.review_listing(item, player['Name'], reference) if bowman else rookie_review.review_listing(item, reference)
        if auction and review['status'] == 'rejected':
            reasons.update(review['reasons'])
            continue
        accepted.append({**row, 'serial': serial, 'is_499': prospect_prices.is_499(title),
                         'review': review, 'price_grade': prospect_prices.grade_bucket(row)})
    if auction:
        accepted.sort(key=lambda row: row['end_time'])
    return dict(player=player, rows=accepted, expected_year=reference['year'] if reference else None,
                review_summary=dict(candidates=len(unique), passed=len(accepted), rejected=len(unique)-len(accepted),
                                    unverified=sum(not row['review']['year_verified'] for row in accepted),
                                    unavailable=unavailable, reasons=dict(reasons)),
                fetched_at=now.isoformat(), possibly_truncated=len(raw) >= 10000)


def check_hours(hours: int):
    if hours not in (0, 6, 12, 24, 48, 120):
        raise HTTPException(422, 'hours must be 0, 6, 12, 24, 48, or 120')


@router.get('/bowman-war-auctions')
@router.get('/topps-auctions')
def topps_players(season: int | None = None):
    season, rows, thresholds = cosmic.players(season, batting_limit=200, pitching_limit=75, qualified=False)
    return dict(season=season, rows=rows, **thresholds)


@router.get('/topps-auctions/{player_id}')
def topps_search(player_id: str, season: int | None = None, hours: int = 24):
    check_hours(hours)
    _, players, _ = cosmic.players(season, batting_limit=200, pitching_limit=75, qualified=False)
    player = next((row for row in players if row['prospect_id'] == player_id), None)
    if player is None:
        raise HTTPException(404, 'Player is outside the top 200 batting / top 75 pitching WAR universe.')
    return scan(player, hours)


@router.get('/bowman-war-auctions/{player_id}')
def bowman_search(player_id: str, season: int | None = None, hours: int = 24):
    check_hours(hours)
    _, players, _ = cosmic.players(season, batting_limit=200, pitching_limit=75, qualified=False)
    player = next((row for row in players if row['prospect_id'] == player_id), None)
    if player is None:
        raise HTTPException(404, 'Player is outside the top 200 batting / top 75 pitching WAR universe.')
    return scan(player, hours, bowman=True)


@router.get('/player-watchlist')
def player_watchlist(list_id: str = 'all'):
    return {'rows': watched_players(list_id)}


@router.get('/player-watchlist/{player_id}')
def watched_search(player_id: str, list_id: str = 'all'):
    player = next((row for row in watched_players(list_id) if row['prospect_id'] == player_id), None)
    if player is None:
        raise HTTPException(404, 'Player is not on the selected watchlist.')
    return scan(player)
