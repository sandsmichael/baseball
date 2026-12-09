"""Named local watchlists with durable, atomic SQLite writes."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from bball.storage import DataStore

DEFAULT_LIST = 'prospects'


@contextmanager
def database(store: DataStore):
    path = store.path('research', 'prospect_watchlist', 'watchlist').with_suffix('.sqlite3')
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS prospects (id TEXT PRIMARY KEY, saved_at TEXT NOT NULL, snapshot TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS watchlists (id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, kind TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS watched_players (list_id TEXT NOT NULL, id TEXT NOT NULL, saved_at TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY (list_id, id))')
        if db.execute('PRAGMA user_version').fetchone()[0] == 0:
            db.executemany('INSERT INTO watchlists VALUES (?, ?, ?)', [
                (DEFAULT_LIST, 'Prospect Watchlist', 'prospects'), ('cards', 'Card Watchlist', 'cards')])
            db.execute('INSERT INTO watched_players SELECT ?, id, saved_at, snapshot FROM prospects', (DEFAULT_LIST,))
            db.execute('PRAGMA user_version = 1')
        yield db


def lists(store: DataStore) -> list[dict]:
    with database(store) as db:
        rows = db.execute('SELECT id, name, kind FROM watchlists ORDER BY rowid').fetchall()
    return [dict(zip(('id', 'name', 'kind'), row)) for row in rows]


def create_list(store: DataStore, name: str, kind: str) -> dict:
    name = name.strip()
    if not name or len(name) > 80:
        raise ValueError('Enter a watchlist name between 1 and 80 characters')
    if kind not in ('prospects', 'cards'):
        raise ValueError('Choose a prospect or card watchlist')
    result = {'id': uuid4().hex, 'name': name, 'kind': kind}
    with database(store) as db:
        try:
            db.execute('INSERT INTO watchlists VALUES (?, ?, ?)', tuple(result.values()))
        except sqlite3.IntegrityError as exc:
            raise ValueError('A watchlist with that name already exists') from exc
    return result


def require_list(db, list_id: str):
    row = db.execute('SELECT kind FROM watchlists WHERE id = ?', (list_id,)).fetchone()
    if row is None:
        raise KeyError(list_id)


def entries(store: DataStore, list_id: str = DEFAULT_LIST) -> list[dict]:
    with database(store) as db:
        require_list(db, list_id)
        rows = db.execute('SELECT id, saved_at, snapshot FROM watched_players WHERE list_id = ? ORDER BY saved_at DESC', (list_id,)).fetchall()
    result = []
    for player_id, saved_at, raw in rows:
        snapshot = json.loads(raw)
        player = snapshot['player']
        result.append({**{k: player.get(k) for k in ('Name', 'Team', 'Pos', 'Level', 'FV', 'ETA', 'Risk', 'overall_rank')},
                       'prospect_id': player_id, 'season': snapshot['season'], 'saved_at': saved_at})
    return result


def save(store: DataStore, player_id: str, snapshot: dict, list_id: str = DEFAULT_LIST) -> None:
    with database(store) as db:
        require_list(db, list_id)
        db.execute('INSERT INTO watched_players VALUES (?, ?, ?, ?) ON CONFLICT(list_id, id) DO NOTHING',
                   (list_id, player_id, datetime.now(timezone.utc).isoformat(), json.dumps(snapshot, allow_nan=False)))


def read(store: DataStore, player_id: str, list_id: str = DEFAULT_LIST) -> dict:
    with database(store) as db:
        require_list(db, list_id)
        row = db.execute('SELECT snapshot FROM watched_players WHERE list_id = ? AND id = ?', (list_id, player_id)).fetchone()
    if row is None:
        raise KeyError(player_id)
    return json.loads(row[0])


def remove(store: DataStore, player_id: str, list_id: str = DEFAULT_LIST) -> None:
    with database(store) as db:
        require_list(db, list_id)
        db.execute('DELETE FROM watched_players WHERE list_id = ? AND id = ?', (list_id, player_id))

