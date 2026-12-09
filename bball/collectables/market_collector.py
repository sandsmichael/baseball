"""Scheduled discovery/imports and a dedicated, persistent final-minute watcher."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import fcntl
import json
import logging
import signal
import time
import threading
import requests

import pandas as pd

from bball.storage import DataStore
from . import bowman_discounts as market, market_history as history
from .ebay import Ebay, EbayAccessError

log = logging.getLogger(__name__)
# Relative to scheduled auction end; the final observations are NOT completed sales.
OFFSETS = (-60, -30, -10, 15, 120, 3600)
_local = threading.local()

class FastSession(requests.Session):
    def request(self, *args, **kwargs):
        kwargs['timeout'] = (3, 5)
        return super().request(*args, **kwargs)


def watched_item(item_id):
    if not hasattr(_local, 'ebay'):
        _local.ebay = Ebay(session=FastSession())
    return _local.ebay.item(item_id)


def safe_row(row):
    from api.serializers import records
    return records(pd.DataFrame([row]))[0]


def due_auctions(store, now=None, limit=20):
    now = now or time.time()
    with market.database(store) as db:
        db.execute('BEGIN IMMEDIATE')
        rows = list(db.execute("SELECT item_id,player_id,season,end_time,payload,stage FROM tracked_auctions WHERE status='watching' AND next_check<=? ORDER BY next_check LIMIT ?", (now,limit)))
        # Lease survives worker crashes; overdue work is recovered on restart.
        for row in rows:
            db.execute('UPDATE tracked_auctions SET next_check=? WHERE item_id=?', (now+90,row[0]))
    return rows


def observe(store, task, fetch=None, now_fn=time.time):
    item_id,pid,season,end,raw,stage = task
    before = json.loads(raw)
    fetch = fetch or watched_item
    try:
        detail = safe_row(fetch(item_id))
        if not market.positive(detail.get('price')) or detail.get('currency') != before.get('currency'):
            raise ValueError('Item response has no usable current price in the listing currency')
        at = now_fn()
        stamp = datetime.fromtimestamp(at, UTC).isoformat()
        # Preserve identity and known fields when the provider omits them.
        observed = {**before, **{k:v for k,v in detail.items() if v is not None},
                    'price_observed_at':stamp,
                    'observation_kind':'live_bid' if at < end else 'post_close_observation'}
        new_end = history.timestamp(detail.get('end_time')) or end
        final = stamp if 0 < new_end-at <= 60 else None
        future = [(i,new_end+offset) for i,offset in enumerate(OFFSETS) if new_end+offset > at+1]
        next_stage,next_check = future[0] if future else (len(OFFSETS),at)
        status = 'watching' if future else 'ended_unconfirmed'
        with market.database(store) as db:
            db.execute('INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)', (pid,'auction_watch',item_id,stamp,json.dumps(observed,allow_nan=False)))
            db.execute('''UPDATE tracked_auctions SET payload=?,observed_at=?,end_time=?,stage=?,next_check=?,status=?,error=NULL,
                final_minute_at=COALESCE(?,final_minute_at) WHERE item_id=? AND observed_at<=?''',
                (json.dumps(observed,allow_nan=False),stamp,new_end,next_stage,next_check,status,final,item_id,stamp))
        return {'item_id':item_id,'status':status,'final_minute':bool(final)}
    except Exception as exc:
        at = now_fn()
        # A failed final-minute call retries promptly; post-close misses never invent a sale.
        if at < end:
            next_check = min(at+5,end+15); status='watching'
        else:
            future = [end+x for x in OFFSETS if end+x>at+5]
            next_check = future[0] if future else at; status='watching' if future else 'ended_unconfirmed'
        with market.database(store) as db:
            db.execute('UPDATE tracked_auctions SET next_check=?,status=?,error=? WHERE item_id=?', (next_check,status,str(exc),item_id))
        log.warning('Auction %s: %s',item_id,exc)
        return {'item_id':item_id,'error':str(exc)}


def watch(store, once=False):
    stopped = False
    def stop(*args):
        nonlocal stopped
        stopped=True
    signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGINT,stop)
    # Only four concurrent item lookups. Discovery/import jobs never occupy this worker.
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending=set(); last_heartbeat=0
        while not stopped:
            done={job for job in pending if job.done()}
            for job in done: job.result()
            pending-=done
            if len(pending)<4:
                for task in due_auctions(store,limit=4-len(pending)):
                    pending.add(pool.submit(observe,store,task))
            if time.time()-last_heartbeat>=30:
                history.state(store,'watch',{'status':'running','heartbeat':datetime.now(UTC).isoformat(),'in_flight':len(pending),'offset_seconds':list(OFFSETS)})
                last_heartbeat=time.time()
            if once:
                for job in pending: job.result()
                break
            time.sleep(1)
    history.state(store,'watch',{'status':'stopped','heartbeat':datetime.now(UTC).isoformat()})


def discovery(store):
    from api.routers.bowman_discounts import players,scan
    season,universe=players()
    started=datetime.now(UTC).isoformat()
    previous=history.state(store,'discovery')
    # Resume interrupted rounds; finished rounds start fresh on the next timer tick.
    completed=set(previous.get('completed_ids',[])) if previous.get('status')=='running' and previous.get('season')==season else set()
    failures=[]
    for p in universe:
        pid=p['prospect_id']
        if pid in completed: continue
        history.state(store,'discovery',{'status':'running','started_at':started,'season':season,'completed':len(completed),'total':len(universe),'completed_ids':sorted(completed),'current':p['Name']})
        try:
            result=scan(pid,season=season,hours=0,refresh=True,import_completed=False)
            if result.get('search_errors'): failures.append(pid)
            else: completed.add(pid)
        except Exception:
            failures.append(pid);log.exception('Discovery failed for %s',p['Name'])
    history.state(store,'discovery',{'status':'partial' if failures else 'complete','finished_at':datetime.now(UTC).isoformat(),'season':season,'completed':len(completed),'total':len(universe),'failed_ids':failures,'completed_ids':sorted(completed)})


def completed_sales(store):
    from api.routers.bowman_discounts import players
    from api.serializers import records
    from .prospect_review import normalize
    _,universe=players();ebay=Ebay();added=0;failures=[];status='complete'
    for player in universe:
        try:
            rows=records(ebay.sold(f"{normalize(player['Name'])} (Bowman,Topps) (auto,autos,autograph,autographs,autographed) (250,299,499)",aspects={'Sport':'Baseball'},limit=10000))
            result=history.import_sales(store,player['prospect_id'],rows)
            added+=result['added']
        except EbayAccessError:
            status='unavailable';failures.append('eBay sold-history access is unavailable for this account');break
        except Exception:
            failures.append(player['prospect_id']);log.exception('Sold import failed')
    history.state(store,'sold_import',{'status':status if not failures or status=='unavailable' else 'partial','added':added,'errors':failures,'finished_at':datetime.now(UTC).isoformat()})


def recalculate(store):
    # Values are derived at read time from the durable ledger and chosen filters.
    # Record this generation for UI freshness without overwriting concurrent scans.
    status=history.status(store)
    history.state(store,'valuation',{'status':'complete','finished_at':datetime.now(UTC).isoformat(),'sales':status['sales']})


def run(store, job):
    folder=store.path('collectables','bowman_discounts','locks').with_suffix('');folder.mkdir(parents=True,exist_ok=True)
    # Discovery and imports serialize; the time-sensitive watcher has its own lock.
    lock_name='watch' if job=='watch' else 'collection'
    with (folder/(lock_name+'.lock')).open('w') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            log.info('Another %s job is active; waiting for the collection lock',lock_name)
            fcntl.flock(lock,fcntl.LOCK_EX)
        if job=='watch': watch(store);return
        if job=='discover': discovery(store)
        elif job=='import':
            completed_sales(store)
        elif job=='backfill':
            replay=history.migrate(store)
            history.state(store,'backfill',{'status':'complete','replayed':replay,'finished_at':datetime.now(UTC).isoformat()})
        recalculate(store)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job',choices=['discover','watch','import','backfill'])
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    run(DataStore(),args.job)
