"""Projection provider metadata and persistent named draft orders."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator

from bball.fantasy import draft_saves
from bball.fantasy.scoring import PRESEASON_ONLY_SYSTEMS, PROJECTION_SYSTEMS, SCORING_TYPES, YAHOO_SCORING

from ..deps import get_data
from ..projections import projection_table
from ..stat_scales import Scale


router = APIRouter(prefix='/api/fantasy/draft', tags=['draft'])

SYSTEM_LABELS = {'steamer': 'Steamer', 'steamerr': 'Steamer (RoS)', 'zips': 'ZiPS', 'zipr': 'ZiPS (RoS)',
                 'atc': 'ATC', 'thebat': 'THE BAT', 'thebatx': 'THE BAT X', 'fangraphs': 'Depth Charts'}


@router.get('/systems')
def systems():
    return {
        'systems': [{'key': s, 'label': SYSTEM_LABELS.get(s, s), 'preseason_only': s in PRESEASON_ONLY_SYSTEMS}
                    for s in PROJECTION_SYSTEMS],
        'scoring_types': list(SCORING_TYPES),
        'scoring': YAHOO_SCORING,
    }


SaveName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PlayerId = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class CreateSave(BaseModel):
    name: SaveName
    context: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    order: list[PlayerId] = Field(min_length=1, max_length=2000)

    @field_validator('order')
    @classmethod
    def unique_players(cls, value):
        if len(set(value)) != len(value):
            raise ValueError('Player IDs must be unique')
        return value


class UpdateSave(BaseModel):
    name: SaveName
    revision: int = Field(ge=1)
    order: list[PlayerId] | None = Field(default=None, min_length=1, max_length=2000)

    @field_validator('order')
    @classmethod
    def unique_players(cls, value):
        return CreateSave.unique_players(value) if value is not None else value


def _save_operation(operation, *args, **kwargs):
    try:
        return operation(get_data().store, *args, **kwargs)
    except KeyError as exc:
        raise HTTPException(404, 'Draft save not found') from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/saves')
def saved_orders(context: str = Query(min_length=1, max_length=300)):
    return {'saves': draft_saves.list_saves(get_data().store, context)}


@router.post('/saves', status_code=201)
def create_order(body: CreateSave):
    return _save_operation(draft_saves.write_save, **body.model_dump())


@router.put('/saves/{save_id}')
def update_order(save_id: UUID, body: UpdateSave):
    return _save_operation(draft_saves.write_save, save_id=str(save_id), **body.model_dump())


@router.delete('/saves/{save_id}', status_code=204)
def delete_order(save_id: UUID, revision: int = Query(ge=1)):
    _save_operation(draft_saves.delete_save, str(save_id), revision)
    return Response(status_code=204)


@router.get('/leaderboard')
def leaderboard(kind: Literal['bat', 'pit'] = 'bat', system: str = 'atc', season: int | None = None, scale: Scale = 'raw'):
    """Projection and actual-season values for fantasy leaderboards and draft prep."""
    return projection_table(kind, system, season, scale, fantasy=True)
