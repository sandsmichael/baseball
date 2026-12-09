"""Data store: manifest summary and background refresh jobs."""
import itertools
import json
import logging
import re
import threading
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from bball.data import DATASETS, parse_seasons
from bball.fantasy.scoring import PRESEASON_ONLY_SYSTEMS, PROJECTION_SYSTEMS

from .. import tabular
from ..deps import get_data
from ..schemas import RefreshRequest
from ..serializers import records

log = logging.getLogger(__name__)
router = APIRouter(prefix='/api/data', tags=['data'])

MAX_JOBS = 50
_jobs: dict[int, dict] = {}
_ids = itertools.count(1)
_lock = threading.Lock()


@router.get('/status')
def status():
    """Store manifest summarized per (source, dataset)."""
    m = get_data().store.manifest()
    if m.empty:
        return {'datasets': [], 'total_bytes': 0, 'total_files': 0, 'refreshable': [*DATASETS, 'projections']}
    g = m.groupby(['source', 'dataset'])
    summary = g.agg(files=('key', 'size'), min_key=('key', 'min'), max_key=('key', 'max'),
                    rows=('rows', 'sum'), bytes=('bytes', 'sum'), last_updated=('updated', 'max')).reset_index()
    return {'datasets': records(summary), 'total_bytes': int(m['bytes'].sum()), 'total_files': len(m),
            'refreshable': [*DATASETS, 'projections']}


def _run(job_id: int, req: RefreshRequest) -> None:
    job = _jobs[job_id]
    job.update(status='running', started=datetime.now().isoformat())
    d = get_data()
    try:
        if req.dataset == 'projections':
            systems = [req.system] if req.system else [s for s in PROJECTION_SYSTEMS if s not in PRESEASON_ONLY_SYSTEMS]
            results = []
            for system in systems:
                for kind in ('bat', 'pit'):
                    try:
                        rows, st = len(d.projections(kind, system, refresh=True)), 'ok'
                    except Exception as e:
                        rows, st = 0, f'error: {e}'
                    results.append({'dataset': f'projections/{system}_{kind}', 'status': st, 'rows': rows})
        else:
            seasons = parse_seasons(req.seasons, d.current_season)
            results = records(d.backfill(min(seasons), max(seasons), [req.dataset], sleep=1.0, refresh=True))
        errors = [r for r in results if r['status'] != 'ok']
        job.update(status='error' if errors and len(errors) == len(results) else 'done', results=results)
    except Exception as e:
        log.exception('refresh job %s failed', job_id)
        job.update(status='error', error=str(e))
    job['finished'] = datetime.now().isoformat()


@router.post('/refresh', status_code=202)
def refresh(req: RefreshRequest, background: BackgroundTasks):
    """Re-fetch ``dataset`` for ``seasons`` in the background; poll ``GET /api/data/jobs``."""
    if req.dataset not in (*DATASETS, 'projections'):
        raise HTTPException(422, f'dataset must be one of {[*DATASETS, "projections"]}')
    if req.system and req.system not in PROJECTION_SYSTEMS:
        raise HTTPException(422, f'system must be one of {PROJECTION_SYSTEMS}')
    try:
        parse_seasons(req.seasons)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    with _lock:
        job_id = next(_ids)
        _jobs[job_id] = {'id': job_id, 'dataset': req.dataset, 'seasons': req.seasons, 'system': req.system,
                         'status': 'queued', 'created': datetime.now().isoformat(), 'started': None,
                         'finished': None, 'results': [], 'error': None}
        for old in sorted(_jobs)[:-MAX_JOBS]:
            del _jobs[old]
    background.add_task(_run, job_id, req)
    return _jobs[job_id]


@router.get('/jobs')
def jobs():
    """Recent refresh jobs, newest first."""
    return {'jobs': sorted(_jobs.values(), key=lambda j: j['id'], reverse=True)}


@router.get('/jobs/{job_id}')
def job(job_id: int):
    if job_id not in _jobs:
        raise HTTPException(404, f'no job {job_id}')
    return _jobs[job_id]


_NAME = re.compile(r'^[\w.-]+$')


def _dataset_files(source: str, dataset: str):
    """Manifest rows for one stored dataset (404 if it doesn't exist)."""
    if not (_NAME.match(source) and _NAME.match(dataset)):
        raise HTTPException(404, f'no dataset {source}/{dataset}')
    m = get_data().store.manifest()
    files = m[(m['source'] == source) & (m['dataset'] == dataset)]
    if files.empty:
        raise HTTPException(404, f'no dataset {source}/{dataset}')
    return files.sort_values('key', ascending=False)


@router.get('/datasets/{source}/{dataset}')
def dataset_rows(source: str, dataset: str, key: str | None = None, q: str | None = None,
                 filters: str | None = Query(None, description='JSON object {column: expression}'),
                 sort: str | None = None, desc: bool = False,
                 page: int = Query(0, ge=0), page_size: int = Query(25, ge=1, le=500)):
    """One page of a stored file's raw rows, filtered and sorted server-side (see ``api.tabular``).

    ``key`` picks the file (season, date, ...); default is the newest. The response also lists
    every ``keys`` entry with its shape so the client can switch files.
    """
    files = _dataset_files(source, dataset)
    key = key or files['key'].iloc[0]
    if key not in set(files['key']):
        raise HTTPException(404, f'no key {key!r} in {source}/{dataset}')
    try:
        parsed = json.loads(filters) if filters else {}
    except json.JSONDecodeError as e:
        raise HTTPException(422, f'filters must be a JSON object: {e}') from e
    if not isinstance(parsed, dict):
        raise HTTPException(422, 'filters must be a JSON object')
    df = tabular.load(get_data().store.path(source, dataset, key))
    result = tabular.query(df, q=q, filters={str(k): str(v) for k, v in parsed.items()},
                           sort=sort, desc=desc, page=page, page_size=page_size)
    return {'source': source, 'dataset': dataset, 'key': key,
            'keys': records(files[['key', 'rows', 'cols', 'bytes', 'updated']]), **result}
