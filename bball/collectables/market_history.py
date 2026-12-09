"""Durable sale events, auction observations, and resumable collector state.

Live bids are stored separately and can never become sale events implicitly.
"""
from datetime import UTC, datetime
import hashlib
import json
import re
import time

from . import bowman_discounts as market


def initialize(db):
    db.execute('''CREATE TABLE IF NOT EXISTS sale_events (
        dataset TEXT, event_key TEXT, player_id TEXT, payload TEXT, first_seen TEXT, last_seen TEXT,
        PRIMARY KEY(dataset,event_key))''')
    db.execute('CREATE INDEX IF NOT EXISTS sale_player ON sale_events(player_id)')
    db.execute('''CREATE TABLE IF NOT EXISTS tracked_auctions (
        item_id TEXT PRIMARY KEY, player_id TEXT, season INTEGER, end_time REAL,
        payload TEXT, observed_at TEXT, next_check REAL, stage INTEGER DEFAULT 0,
        status TEXT DEFAULT 'watching', error TEXT, final_minute_at TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS auction_due ON tracked_auctions(status,next_check)')
    db.execute('CREATE TABLE IF NOT EXISTS collector_state (name TEXT PRIMARY KEY, payload TEXT)')
    db.execute('''CREATE TABLE IF NOT EXISTS psa_sources (
        spec_id TEXT PRIMARY KEY, url TEXT, player_id TEXT, identity TEXT,
        status TEXT DEFAULT 'pending', error TEXT, checked_at TEXT, next_url TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS import_issues (
        source TEXT, item_key TEXT, reason TEXT, observed_at TEXT,
        PRIMARY KEY(source,item_key,reason))''')


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return parsed.timestamp() if parsed.tzinfo else None
    except (ValueError, TypeError):
        return None


def event_key(row):
    # Same original sale across aggregators counts once within each independent dataset.
    url = row.get('original_url') or row.get('url') or ''
    ebay = re.search(r'ebay\.[^/]+/itm/(?:[^/]+/)?(\d{9,})', url)
    if ebay:
        return 'ebay:' + ebay[1]
    if row.get('original_sale_id'):
        return f"{row.get('marketplace', 'unknown')}:{row['original_sale_id']}"
    if row.get('psa_sale_id'):
        return f"psa:{row.get('psa_spec_id', '')}:{row['psa_sale_id']}:{row.get('sold_at', '')}"
    return str(row['item_id'])


def import_sales(store, player_id, rows, dataset='database'):
    if dataset not in ('database', 'psa'):
        raise ValueError('Unknown sale dataset')
    now = datetime.now(UTC).isoformat()
    added = excluded = 0
    with market.database(store) as db:
        for row in rows:
            reason = None
            sold_at = timestamp(row.get('sold_at'))
            if row.get('observation_kind') in ('live_bid', 'post_close_observation'):
                reason = 'Auction observation is not a confirmed sale'
            elif not row.get('item_id') or not market.positive(row.get('sold_price')) or row.get('currency') != 'USD':
                reason = 'Missing transaction identity, positive USD sale price or currency'
            elif sold_at is None or sold_at > datetime.now(UTC).timestamp():
                reason = 'Missing, timezone-naive or future sale date'
            elif dataset == 'psa' and not (row.get('psa_spec_id') and row.get('source_url') and row.get('verified_identity')):
                reason = 'PSA record requires spec, source and exact card identity'
            if reason:
                excluded += 1
                key = row.get('item_id') or hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
                db.execute('INSERT OR REPLACE INTO import_issues VALUES (?,?,?,?)', (dataset, key, reason, now))
                continue
            payload = {**row, 'dataset': dataset, 'player_id': str(player_id)}
            key = event_key(payload)
            payload['event_key'] = key
            before = db.execute('SELECT 1 FROM sale_events WHERE dataset=? AND event_key=?', (dataset, key)).fetchone()
            db.execute('''INSERT INTO sale_events VALUES (?,?,?,?,?,?) ON CONFLICT(dataset,event_key)
                DO UPDATE SET payload=excluded.payload,last_seen=excluded.last_seen''',
                (dataset, key, str(player_id), json.dumps(payload, allow_nan=False), now, now))
            added += before is None
            if key.startswith('ebay:'):
                legacy = key.split(':',1)[1]
                db.execute("UPDATE tracked_auctions SET status='sale_confirmed',error=NULL WHERE item_id IN (?,?,?)", (row['item_id'],legacy,f'v1|{legacy}|0'))
    return {'added': added, 'excluded': excluded}


def sales(store, player_id=None):
    with market.database(store) as db:
        query = 'SELECT player_id,payload FROM sale_events'
        rows = db.execute(query + (' WHERE player_id=?' if player_id is not None else ''), (str(player_id),) if player_id is not None else ())
        out = {}
        for pid, payload in rows:
            out.setdefault(pid, []).append(json.loads(payload))
        return out.get(str(player_id), []) if player_id is not None else out


def ebay_sale(row):
    """Require direct completed-sale provider evidence, never an aggregator or bid."""
    return (row.get('source_provider') == 'ebay_marketplace_insights'
            and row.get('observation_kind') == 'confirmed_sale'
            and row.get('dataset', 'database') == 'database')


def query_sales(store, player_id=None):
    saved = sales(store, player_id)
    if player_id is not None:
        return [r for r in saved if ebay_sale(r)]
    return {pid: [r for r in rows if ebay_sale(r)] for pid, rows in saved.items()}


def state(store, name, payload=None):
    with market.database(store) as db:
        if payload is not None:
            db.execute('INSERT OR REPLACE INTO collector_state VALUES (?,?)', (name, json.dumps(payload)))
        row = db.execute('SELECT payload FROM collector_state WHERE name=?', (name,)).fetchone()
        return json.loads(row[0]) if row else {}


def track(store, player_id, season, rows, observed_at):
    with market.database(store) as db:
        for row in rows:
            end = timestamp(row.get('end_time'))
            if row.get('format') != 'auction' or end is None:
                continue
            payload = {**row, 'price_observed_at': observed_at, 'observation_kind': 'live_bid'}
            db.execute('''INSERT INTO tracked_auctions(item_id,player_id,season,end_time,payload,observed_at,next_check)
                VALUES (?,?,?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET
                payload=CASE WHEN excluded.observed_at>=tracked_auctions.observed_at THEN excluded.payload ELSE tracked_auctions.payload END,
                observed_at=MAX(excluded.observed_at,tracked_auctions.observed_at),
                next_check=CASE WHEN excluded.observed_at>=tracked_auctions.observed_at AND excluded.end_time!=tracked_auctions.end_time THEN excluded.next_check ELSE tracked_auctions.next_check END,
                stage=CASE WHEN excluded.observed_at>=tracked_auctions.observed_at AND excluded.end_time!=tracked_auctions.end_time THEN 0 ELSE tracked_auctions.stage END,
                status=CASE WHEN excluded.observed_at>=tracked_auctions.observed_at AND excluded.end_time!=tracked_auctions.end_time THEN 'watching' ELSE tracked_auctions.status END,
                end_time=CASE WHEN excluded.observed_at>=tracked_auctions.observed_at THEN excluded.end_time ELSE tracked_auctions.end_time END
                ''', (row['item_id'], str(player_id), season, end, json.dumps(payload, allow_nan=False), observed_at, end-60))
            if end < time.time()-3600:
                db.execute("UPDATE tracked_auctions SET status='ended_unconfirmed' WHERE item_id=? AND status='watching'", (row['item_id'],))


def overlay(store, snapshots):
    with market.database(store) as db:
        tracked = {item: (json.loads(raw), observed) for item, raw, observed in db.execute('SELECT item_id,payload,observed_at FROM tracked_auctions')}
    for snapshot in snapshots.values():
        for i, row in enumerate(snapshot['rows']):
            found = tracked.get(row['item_id'])
            if found and found[1] >= snapshot['fetched_at']:
                snapshot['rows'][i] = {**row, **found[0], 'rc_logo_review': row.get('rc_logo_review')}
    return snapshots


def migrate(store):
    """Replay already-paid/saved observations, including sales older than provider windows."""
    from collections import defaultdict
    grouped = defaultdict(dict)
    with market.database(store) as db:
        for pid, raw in db.execute("SELECT player_id,payload FROM observations WHERE source='sold' ORDER BY as_of"):
            row = json.loads(raw)
            grouped[pid][row['item_id']] = row
        snapshots = [(pid, season, json.loads(raw)) for pid, season, raw in db.execute('SELECT player_id,season,snapshot FROM scans')]
    for pid, rows in grouped.items():
        for dataset in ('database', 'psa'):
            import_sales(store, pid, [r for r in rows.values() if ebay_sale(r) and r.get('dataset', 'database') == dataset], dataset)
    for pid, season, snapshot in snapshots:
        track(store, pid, season, snapshot['rows'], snapshot['fetched_at'])
    return {'players': len(grouped), 'sales': sum(len(r) for r in grouped.values())}


def status(store):
    with market.database(store) as db:
        jobs = {name: json.loads(raw) for name, raw in db.execute('SELECT name,payload FROM collector_state')}
        counts = dict(db.execute('SELECT dataset,COUNT(*) FROM sale_events GROUP BY dataset'))
        sources = [dict(zip(('spec_id','url','player_id','status','error','checked_at'), r)) for r in db.execute('SELECT spec_id,url,player_id,status,error,checked_at FROM psa_sources')]
        watches = dict(db.execute('SELECT status,COUNT(*) FROM tracked_auctions GROUP BY status'))
    jobs = {k: v for k, v in jobs.items() if k not in ('courtyard_import', 'psa_import')}
    counts = {'database': sum(len(r) for r in query_sales(store).values())}
    return {'jobs': jobs, 'sales': counts, 'psa_sources': [], 'auctions': watches}


def valuated(snapshot, rows, sale_days=90, last_sales=0, value_basis='database'):
    from . import rookie_review
    player = snapshot.get('player', {})
    name = player.get('Name', '')
    reference = rookie_review.year_reference(str(player.get('prospect_id', '')), name)
    result = market.evaluate(name, snapshot['rows'], [r for r in rows if ebay_sale(r)],
                             rookie_reference=reference, sale_days=sale_days,
                             last_sales=last_sales, value_basis=value_basis)
    return {**snapshot, **result, 'sold_observations': [r for r in rows if ebay_sale(r)]}
