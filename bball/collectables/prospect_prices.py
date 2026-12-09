"""Persist per-player /499 active-listing medians, with an explicit price basis."""
from contextlib import closing, contextmanager
import json
import math
import re
import sqlite3
from statistics import median

from bball.storage import DataStore
from bball.collectables.prospect_review import autograph_mark
from bball.collectables import cards

SELECTION_VERSION = 'auto-grade-v3'


def is_499(title: str) -> bool:
    return bool(re.search(r'/\s*499\b|\b(?:out\s+of|numbered\s+to)\s+499\b', title, re.I))


def grade_bucket(row: dict) -> str | None:
    """Keep raw, PSA 9, and PSA 10 card grades separate; uncertain/other slabs are neither."""
    title = row.get('title', '')
    parsed = cards.parse_title(title)
    grader = row.get('grader') or parsed['grader']
    grade = row.get('grade') if row.get('grade') is not None else parsed['grade']
    condition = str(row.get('condition') or '').lower()
    graders = re.findall(r'\b(' + '|'.join(cards.GRADER_NAMES) + r')\b', title, re.I)
    if parsed['grader'] and (grader != parsed['grader'] or grade != parsed['grade']):
        return None
    if (grader == 'PSA' and grade in (9, 10) and all(g.upper() == 'PSA' for g in graders)
            and 'ungraded' not in condition and not re.search(r'\b(?:raw|ungraded)\b', title, re.I)):
        return f'psa{int(grade)}'
    if ('psa' in title.lower() or grader or grade is not None or graders or re.search(r'\bgraded\b', condition)
            or re.search(r'\b(?:graded|slab(?:bed)?|gem\s*(?:mint|mt)|grade\s*\d|PSA\s*/?\s*DNA)\b', title, re.I)):
        return None
    return 'raw'


def summarize(rows: list[dict], as_of: str, possibly_truncated: bool = False) -> dict:
    """One price per unique listing, separated by raw / PSA 9 / PSA 10 card grade."""
    matches = {r['item_id']: r for r in rows if r.get('item_id') and is_499(r.get('title', ''))
               and autograph_mark(r.get('title', ''))}
    priced = [r for r in matches.values()
              if r.get('currency') == 'USD' and isinstance(r.get('price'), (float, int))
              and math.isfinite(r['price']) and r['price'] > 0]
    groups = {}
    for bucket in ('raw', 'psa9', 'psa10'):
        group = [r for r in priced if grade_bucket(r) == bucket]
        groups[bucket] = {
            'median': round(median(r['price'] for r in group), 2) if group else None,
            'count': len(group),
            'auction_count': sum(r.get('format') == 'auction' for r in group),
            'unverified_year_count': sum(not r.get('review', {}).get('year_verified', False) for r in group),
        }
    count = sum(group['count'] for group in groups.values())
    return {'selection_version': SELECTION_VERSION, **groups,
            'count': count, 'matched_count': len(matches), 'currency': 'USD',
            'excluded_grade_count': len(priced) - count,
            'as_of': as_of, 'source': 'active_listings', 'possibly_truncated': possibly_truncated,
            'basis': 'USD asking prices and current bids; raw, PSA 9, and PSA 10 separately; shipping and tax excluded'}


@contextmanager
def database(store: DataStore, query_key: str = 'top-prospects'):
    if query_key not in ('top-prospects', 'cosmic-war100', *(f'fv45-{hours}' for hours in (0, 2, 6, 12, 24, 48))):
        raise ValueError('Unknown prospect price query')
    filename = 'medians' if query_key == 'top-prospects' else f'medians-{query_key}'
    path = store.path('collectables', 'prospect_prices', filename).with_suffix('.sqlite3')
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS medians (
            prospect_id TEXT NOT NULL, season INTEGER NOT NULL, as_of TEXT NOT NULL,
            snapshot TEXT NOT NULL, PRIMARY KEY (prospect_id, season))''')
        db.execute('''CREATE TABLE IF NOT EXISTS history (
            prospect_id TEXT NOT NULL, season INTEGER NOT NULL, as_of TEXT NOT NULL,
            snapshot TEXT NOT NULL, PRIMARY KEY (prospect_id, season, as_of))''')
        # Preserve the last observation collected before history was introduced.
        db.execute('INSERT OR IGNORE INTO history SELECT * FROM medians')
        yield db


def save(store: DataStore, prospect_id: str, season: int, snapshot: dict, query_key: str = 'top-prospects') -> None:
    with database(store, query_key) as db:
        db.execute('INSERT OR IGNORE INTO history VALUES (?, ?, ?, ?)',
                   (str(prospect_id), season, snapshot['as_of'], json.dumps(snapshot, allow_nan=False)))
        db.execute('''INSERT INTO medians VALUES (?, ?, ?, ?)
            ON CONFLICT(prospect_id, season) DO UPDATE SET
            as_of=excluded.as_of, snapshot=excluded.snapshot
            WHERE excluded.as_of >= medians.as_of''',
                   (str(prospect_id), season, snapshot['as_of'], json.dumps(snapshot, allow_nan=False)))


def read_all(store: DataStore, season: int, query_key: str = 'top-prospects', selection_version: str = SELECTION_VERSION) -> dict[str, dict]:
    with database(store, query_key) as db:
        rows = db.execute('SELECT prospect_id, snapshot FROM medians WHERE season = ?', (season,)).fetchall()
    snapshots = {key: json.loads(value) for key, value in rows}
    return {key: value for key, value in snapshots.items()
            if value.get('selection_version') == selection_version}


def read_history(store: DataStore, prospect_id: str, query_key: str = 'top-prospects') -> list[dict]:
    """Chronological observations across board seasons, including empty scans."""
    with database(store, query_key) as db:
        rows = db.execute('SELECT season, snapshot FROM history WHERE prospect_id = ? ORDER BY as_of, season',
                          (str(prospect_id),)).fetchall()
    return [{**json.loads(value), 'season': season} for season, value in rows]
