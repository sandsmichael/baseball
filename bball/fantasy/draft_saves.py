"""Named draft orders persisted in the application's pickle DataStore."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import threading
from uuid import uuid4

import pandas as pd

from bball.storage import DataStore

_LOCK = threading.Lock()
_COLUMNS = ['id', 'name', 'context', 'order', 'created_at', 'updated_at', 'revision']


@contextmanager
def _database(store: DataStore):
    # Serialize read/modify/write across threads and API worker processes.
    path = store.path('fantasy', 'draft_orders', 'saves').with_suffix('.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            frame = store.load('fantasy', 'draft_orders', 'saves')
            yield frame.to_dict('records') if frame is not None else []
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def list_saves(store: DataStore, context: str) -> list[dict]:
    with _database(store) as saves:
        return sorted((s for s in saves if s['context'] == context), key=lambda s: s['updated_at'], reverse=True)


def write_save(store: DataStore, *, name: str, context: str | None = None,
               order: list[str] | None = None, save_id: str | None = None,
               revision: int | None = None) -> dict:
    with _database(store) as saves:
        existing = next((s for s in saves if s['id'] == save_id), None)
        if save_id and existing is None:
            raise KeyError(save_id)
        if existing and existing['revision'] != revision:
            raise ValueError('This save changed in another session. Reload it before updating.')
        context = existing['context'] if existing else context
        if any(s['id'] != save_id and s['context'] == context and s['name'].casefold() == name.casefold() for s in saves):
            raise ValueError('A save with this name already exists for this dataset.')
        now = datetime.now(timezone.utc).isoformat()
        result = {**existing} if existing else dict(id=str(uuid4()), context=context, created_at=now, revision=0)
        result.update(name=name, updated_at=now, revision=result['revision'] + 1)
        if order is not None:
            result['order'] = order
        saves = [s for s in saves if s['id'] != save_id] + [result]
        store.save('fantasy', 'draft_orders', 'saves', pd.DataFrame(saves, columns=_COLUMNS))
        return result


def delete_save(store: DataStore, save_id: str, revision: int) -> None:
    with _database(store) as saves:
        existing = next((s for s in saves if s['id'] == save_id), None)
        if existing is None:
            raise KeyError(save_id)
        if existing['revision'] != revision:
            raise ValueError('This save changed in another session. Reload it before deleting.')
        store.save('fantasy', 'draft_orders', 'saves', pd.DataFrame(
            [s for s in saves if s['id'] != save_id], columns=_COLUMNS))
