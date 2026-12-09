"""Short-lived live feeds, isolated from historical stats caches."""
from datetime import date
from typing import Literal

import requests
from fastapi import APIRouter, HTTPException, Query, Path

from bball.research import offseason
from ..cache import cache
from ..deps import get_data

router = APIRouter(prefix='/api/research/offseason', tags=['offseason'])


def league_by_id(league_id):
    league = next((r for r in offseason.LEAGUES if r['id'] == league_id), None)
    if not league:
        raise HTTPException(422, 'Unsupported offseason league')
    return league


def cached(key, ttl, compute):
    try:
        return cache.fetch(f'offseason:{key}', ttl, compute)[0]
    except (requests.RequestException, ValueError, KeyError) as exc:
        raise HTTPException(502, 'Live baseball feed unavailable. Please retry.') from exc


@router.get('/leagues')
def leagues():
    return cached('leagues', 3600, offseason.catalog)


@router.get('/games')
def games(league_id: int, day: date):
    league = league_by_id(league_id)
    return cached(f'games:{league_id}:{day}', 25, lambda: offseason.schedule(league, day))


@router.get('/stats')
def stats(league_id: int, season: int = Query(ge=2000, le=2100),
          group: Literal['hitting', 'pitching'] = 'hitting',
          game_type: Literal['R', 'P'] = 'R'):
    league = league_by_id(league_id)
    return cached(f'stats:{league_id}:{season}:{group}:{game_type}', 60,
                  lambda: offseason.stats(league, season, group, game_type))


@router.get('/games/{game_id}')
def game(game_id: int = Path(gt=0)):
    return cached(f'box:{game_id}', 25, lambda: offseason.boxscore(game_id))


@router.get('/prospects')
def prospects(season: int = Query(ge=2000, le=2100)):
    def compute():
        frame = get_data().prospects(season)
        return {'rows': [{'name': r['Name'], 'prospect_id': str(r['prospect_id']),
                          'org': str(r.get('Team') or '')} for _, r in frame.iterrows()]}
    return cached(f'prospects:{season}', 3600, compute)
