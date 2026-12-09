"""Independent quantitative research studies over the locally stored season archive."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from bball import config
from bball.research.quant import run_study
from ..cache import cache
from ..deps import get_data
from ..serializers import series_dict

router = APIRouter(prefix='/api/research/quant', tags=['quant research'])


@router.get('/{study}')
def study_results(study: Literal['breakout', 'regression'], kind: Literal['bat', 'pit'] = 'bat',
                  season: int | None = None, neighbors: int = Query(30, ge=10, le=100)):
    store = get_data().store
    dataset = 'batting' if kind == 'bat' else 'pitching'
    years = sorted(int(key) for key in store.keys('fangraphs', dataset)
                   if key.isdigit() and 2002 <= int(key) <= config.CURRENT_SEASON and int(key) != 2020)
    completed = config.CURRENT_SEASON if date.today() >= date(config.CURRENT_SEASON, 11, 15) else config.CURRENT_SEASON - 1
    if season is None:
        season = max((year for year in years if year <= completed), default=completed)
    if not 2002 <= season <= config.CURRENT_SEASON or season == 2020:
        raise HTTPException(422, 'Choose a base season from 2002 through the current season, excluding 2020.')
    if season not in years:
        raise HTTPException(404, f'No stored {dataset} data for {season}. Fetch this season in Data first.')
    fingerprint = tuple((year, store.path('fangraphs', dataset, year).stat().st_mtime_ns) for year in years if year <= season)
    key = f'quant:v1:{store.root}:{study}:{kind}:{season}:{neighbors}:{completed}:{fingerprint}'

    def compute():
        frames = {year: store.load('fangraphs', dataset, year) for year in years if year <= season}
        result = run_study(frames, study, kind, season, completed, neighbors)
        result['available_seasons'] = list(reversed(years))
        return series_dict(result)

    result, age = cache.fetch(key, 3600, compute)
    return {**result, 'cached_age': age}
