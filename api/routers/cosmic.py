"""Cosmic Chrome rookie refractors for the WAR leaderboards' top 100 batters and top 25 pitchers."""
from datetime import UTC, datetime

import pandas as pd
import requests
from fastapi import APIRouter, HTTPException

from bball.collectables import cosmic_prices, prospect_prices, prospect_review
from bball.collectables.ebay import Ebay, EbayAccessError, EbayError
from ..deps import get_data
from ..serializers import records
from .research import leaderboard

router = APIRouter(prefix='/api/collectables/cosmic-cards', tags=['collectables'])


def players(season: int | None, batting_limit: int = 100, pitching_limit: int = 25, qualified: bool = True):
    # Each population uses its own leaderboard qualification and WAR ranking.
    batting = leaderboard('batting', season=season, group='value', min_pa=None if qualified else 0, min_ip=None if qualified else 0, limit=None, scale='raw')
    pitching = leaderboard('pitching', season=batting['season'], group='value', min_pa=None if qualified else 0, min_ip=None if qualified else 0, limit=None, scale='raw')
    selected = {}
    for kind, board, limit in [('batting', batting, batting_limit), ('pitching', pitching, pitching_limit)]:
        frame = pd.DataFrame(board['rows'])
        if frame.empty:
            continue
        frame['WAR'] = pd.to_numeric(frame['WAR'], errors='coerce')
        frame = frame.dropna(subset=['IDfg', 'Name', 'WAR'])
        frame = frame[frame['WAR'].map(lambda value: float('-inf') < value < float('inf'))]
        frame = frame.sort_values('WAR', ascending=False, kind='stable').drop_duplicates('IDfg').head(limit)
        for rank, row in enumerate(records(frame), 1):
            player_id = str(int(row['IDfg']))
            if player_id not in selected:
                selected[player_id] = dict(prospect_id=player_id, Name=row['Name'], Team=row.get('Team'),
                    Pos=row.get('Pos') or ('P' if kind == 'pitching' else None), overall_rank=rank,
                    org_rank=None, WAR=row['WAR'], leaderboard_kind=kind)
            selected[player_id][f'{kind}_rank'] = rank
            selected[player_id][f'{kind}_WAR'] = row['WAR']
    return batting['season'], list(selected.values()), dict(min_pa=batting.get('min_pa', 0), min_ip=pitching.get('min_ip', 0))


@router.get('')
def cosmic_players(season: int | None = None):
    season, rows, thresholds = players(season)
    stored = prospect_prices.read_all(get_data().store, season, cosmic_prices.QUERY_KEY, cosmic_prices.SELECTION_VERSION)
    for row in rows:
        row['pricing'] = stored.get(row['prospect_id'])
    return dict(season=season, source_url=f'/research/leaderboards/batting?season={season}&group=value',
                pitching_source_url=f'/research/leaderboards/pitching?season={season}&group=value',
                rows=rows, **thresholds)


@router.get('/{player_id}/history')
def cosmic_history(player_id: str):
    history = prospect_prices.read_history(get_data().store, player_id, cosmic_prices.QUERY_KEY)
    rows = [row for row in history if row.get('selection_version') == cosmic_prices.SELECTION_VERSION]
    return dict(rows=rows, legacy_observations=len(history) - len(rows))


@router.get('/{player_id}')
def cosmic_search(player_id: str, season: int | None = None):
    season, players_rows, _ = players(season)
    player = next((row for row in players_rows if row['prospect_id'] == player_id), None)
    if player is None:
        raise HTTPException(404, 'Player is not in the top 100 qualified batting or top 25 qualified pitching WAR leaderboards for this season.')
    query = f'{prospect_review.normalize(player["Name"])} Cosmic Chrome (rookie,RC) (refractor,refractors)'
    try:
        raw = records(Ebay().search(query, aspects={'Sport': 'Baseball'}, limit=10000))
    except EbayAccessError as exc:
        raise HTTPException(503, 'Live eBay access is unavailable.') from exc
    except (EbayError, requests.RequestException) as exc:
        raise HTTPException(502, 'eBay could not complete this player search. Please retry.') from exc
    unique = {row['item_id']: row for row in raw if row.get('item_id')}
    accepted = []
    for row in unique.values():
        title = row.get('title', '')
        serial = cosmic_prices.serial_number(title)
        if not cosmic_prices.matches(title, player['Name']) or serial is None:
            continue
        accepted.append({**row, 'serial': serial, 'is_499': False, 'price_grade': prospect_prices.grade_bucket(row),
                         'review': dict(evidence=['Title identifies the player, Cosmic Chrome, rookie/RC, refractor, and one serial denominator.'],
                                        sources=[], year_verified=False, expected_year=None,
                                        listing_year=prospect_review.title_year(title), method='Title matching; rookie year not independently verified')})
    fetched_at = datetime.now(UTC).isoformat()
    pricing = cosmic_prices.summarize(accepted, fetched_at, len(raw) >= 10000)
    prospect_prices.save(get_data().store, player_id, season, pricing, cosmic_prices.QUERY_KEY)
    rejected = len(unique) - len(accepted)
    return dict(player=player, season=season, rows=accepted, pricing=pricing, expected_year=None,
                fetched_at=fetched_at, possibly_truncated=len(raw) >= 10000,
                review_summary=dict(candidates=len(unique), passed=len(accepted), rejected=rejected,
                                    unverified=len(accepted), unavailable=0,
                                    reasons={'Title does not identify a single numbered Cosmic Chrome rookie refractor for this player': rejected} if rejected else {}))
