from datetime import UTC, datetime, timedelta
import json

from bball.storage import DataStore
from bball.collectables import bowman_discounts as market, market_history as history, market_collector as collector, psa_sales

NAME='Jane Doe'
IDENT=dict(card_type='topps-rookie',set_name='Topps Chrome',parallel='refractor',year=2024,grade=9,issue='RAJD')
NOW=datetime(2026,12,7,tzinfo=UTC)


def sale(i, days, price, dataset='database'):
    return dict(item_id=str(i),sold_at=(NOW-timedelta(days=days)).isoformat(),sold_price=price,currency='USD',
                verified_identity=IDENT,dataset=dataset,source_url='https://www.psacard.com/spec/psa/123',psa_spec_id='123')


def auction(end=None):
    return dict(item_id='a',title='2024 Topps Chrome Jane Doe RC Auto /499 PSA 9 #RA-JD',format='auction',
                end_time=(end or NOW+timedelta(seconds=60)).isoformat(),price=20,shipping=None,currency='USD')


def test_date_and_count_filters_and_independent_values():
    sold=[sale(i,i,10*i) for i in range(1,17)]+[sale('old',40,1000),sale('older',100,2000),sale('psa',2,500,'psa')]
    result=market.evaluate(NAME,[auction()],sold,now=NOW,sale_days=30)
    db=next(v for v in result['valuations'] if v['dataset']=='database')
    assert db['count']==16 and db['fair_value']==85
    assert result['rows'][0]['estimates']['psa']['fair_value']==500
    for n in (5,10,15):
        r=market.evaluate(NAME,[auction()],sold,now=NOW,sale_days=90,last_sales=n,value_basis='psa')
        assert next(v for v in r['valuations'] if v['dataset']=='database')['count']==n
        assert r['rows'][0]['fair_value']==500 and r['rows'][0]['value_basis']=='psa'
    assert next(v for v in market.evaluate(NAME,[],sold,now=NOW,sale_days=90)['valuations'] if v['dataset']=='database')['count']==17
    assert next(v for v in market.evaluate(NAME,[],sold,now=NOW)['valuations'] if v['dataset']=='database')['count']==18
    missing=market.evaluate(NAME,[auction()],sold[:-1],now=NOW,value_basis='psa')['rows'][0]
    assert missing['fair_value'] is None and not missing['candidate']


def test_durable_sales_deduplicate_source_not_resale_and_never_accept_bids(tmp_path):
    store=DataStore(tmp_path)
    original={**sale('original',2,100),'url':'https://www.ebay.com/itm/123456789012'}
    assert history.import_sales(store,'1',[original])['added']==1
    copy={**original,'item_id':'other-aggregator'}
    assert history.import_sales(store,'1',[copy])['added']==0
    resale={**original,'item_id':'resale','url':'https://www.ebay.com/itm/123456789013'}
    assert history.import_sales(store,'1',[resale])['added']==1
    assert history.import_sales(store,'1',[{**original,'observation_kind':'live_bid'}])['excluded']==1
    history.import_sales(store,'1',[{**original,'dataset':'psa'}],'psa')
    assert len(history.sales(store,'1'))==3
    assert {r['dataset'] for r in history.sales(store,'1')}=={'database','psa'}


def test_watcher_final_minute_and_post_close_never_create_sales(tmp_path, monkeypatch):
    monkeypatch.setattr(history.time, "time", lambda: NOW.timestamp())
    store=DataStore(tmp_path);end=NOW.timestamp()+60
    row=auction();history.track(store,'1',2026,[row],NOW.isoformat())
    tasks=collector.due_auctions(store,now=NOW.timestamp())
    assert len(tasks)==1
    result=collector.observe(store,tasks[0],fetch=lambda _: {**row,'price':200},now_fn=lambda:NOW.timestamp()+2)
    assert result['final_minute']
    with market.database(store) as db:
        record=db.execute('SELECT next_check,stage,final_minute_at,payload FROM tracked_auctions').fetchone()
    assert record[0]==end-30 and record[1]==1 and record[2]
    assert json.loads(record[3])['price']==200
    task=collector.due_auctions(store,now=end+16)[0]
    collector.observe(store,task,fetch=lambda _:{**row,'price':900,'quantity_sold':1},now_fn=lambda:end+17)
    assert history.sales(store,'1')==[]
    with market.database(store) as db:
        payload=json.loads(db.execute('SELECT payload FROM tracked_auctions').fetchone()[0])
    assert payload['observation_kind']=='post_close_observation'


def test_failed_watch_retries_and_concurrent_scan_preserves_latest_bid(tmp_path, monkeypatch):
    monkeypatch.setattr(history.time, "time", lambda: NOW.timestamp())
    store=DataStore(tmp_path);row=auction()
    history.track(store,'1',2026,[row],NOW.isoformat())
    task=collector.due_auctions(store,now=NOW.timestamp())[0]
    def fail(_): raise RuntimeError('unavailable')
    collector.observe(store,task,fetch=fail,now_fn=lambda:NOW.timestamp()+1)
    assert collector.due_auctions(store,now=NOW.timestamp()+3)==[]
    task=collector.due_auctions(store,now=NOW.timestamp()+7)[0]
    collector.observe(store,task,fetch=lambda _:{**row,'price':300},now_fn=lambda:NOW.timestamp()+8)
    history.track(store,'1',2026,[row],NOW.isoformat())
    snap={'1':{'rows':[row],'fetched_at':NOW.isoformat()}}
    assert history.overlay(store,snap)['1']['rows'][0]['price']==300


def test_psa_tables_exclude_guide_and_preserve_actual_sales(tmp_path):
    html='''<h1>2024 Topps Chrome Jane Doe Refractor RA-JD</h1><table><tr><th>Grade</th><th>Price Guide</th></tr><tr><td>9</td><td>$9999</td></tr></table>
    <table><tr><th>Sale Date</th><th>Grade</th><th>Price</th><th>Auction House</th><th>Cert</th></tr>
    <tr><td>12/01/2026</td><td>PSA 9</td><td>$125.00</td><td><a href="https://www.ebay.com/itm/123456789012">eBay</a></td><td>12345</td></tr></table>'''
    rows,_,_=psa_sales.parse_page(html,'https://www.psacard.com/spec/psa/123')
    assert len(rows)==1 and rows[0]['price']==125
    store=DataStore(tmp_path)
    result=psa_sales.ingest(store,'123','1',IDENT,rows,'https://www.psacard.com/spec/psa/123')
    assert result['added']==1 and history.sales(store,'1')[0]['dataset']=='psa'
    assert psa_sales.ingest(store,'123','1',IDENT,rows,'https://www.psacard.com/spec/psa/123')['added']==0
    import pytest
    with pytest.raises(psa_sales.PSAUnavailable): psa_sales.parse_page('<title>Just a moment...</title>','https://www.psacard.com/spec/psa/123')


def test_psa_block_is_visible_and_existing_sales_survive(tmp_path):
    store=DataStore(tmp_path);psa_sales.register(store,'https://www.psacard.com/spec/psa/123','1',IDENT)
    history.import_sales(store,'1',[sale('existing',2,100,'psa')],'psa')
    class Response:
        status_code=403; text='blocked';content=b'blocked'
    class Session:
        def get(self,*args,**kwargs): return Response()
    result=psa_sales.refresh(store,session=Session())
    assert 'error' in result['sources'][0]
    assert len(history.sales(store,'1'))==1
    assert history.status(store)['psa_sources']==[]
    assert history.query_sales(store,'1')==[]


def test_disabled_psa_source_is_not_requested(tmp_path):
    store=DataStore(tmp_path)
    psa_sales.register(store,'https://www.psacard.com/spec/psa/123')
    with market.database(store) as db:
        db.execute("UPDATE psa_sources SET status='disabled'")
    class Session:
        def get(self,*args,**kwargs): raise AssertionError('Disabled source requested')
    assert psa_sales.refresh(store,session=Session())['sources']==[]


def test_migration_never_moves_psa_sales_into_database_estimate(tmp_path):
    store=DataStore(tmp_path)
    record=sale('psa-record',2,400,'psa')
    market.save(store,'1',2026,{'rows':[],'valuations':[],'fetched_at':NOW.isoformat()},[('sold',record)])
    history.migrate(store)
    assert history.sales(store,'1')==[]  # Disabled external imports are not replayed.


def test_query_uses_only_direct_confirmed_ebay_sales_and_preserves_archive(tmp_path):
    store=DataStore(tmp_path)
    verified={**sale('ebay',2,100),'source_provider':'ebay_marketplace_insights','observation_kind':'confirmed_sale'}
    court={**sale('courtyard',2,9999),'source':'Courtyard historical sales','marketplace':'eBay'}
    history.import_sales(store,'1',[verified,court,sale('unattributed',2,8888)])
    history.import_sales(store,'1',[sale('psa',2,7777,'psa')],'psa')
    assert len(history.sales(store,'1'))==4
    assert [r['item_id'] for r in history.query_sales(store,'1')]==['ebay']
    assert history.status(store)['sales']=={'database':1}
    snapshot={'player':{'Name':NAME,'prospect_id':'1'},'rows':[auction()], 'fetched_at':NOW.isoformat()}
    result=history.valuated(snapshot,history.sales(store,'1'),sale_days=0)
    assert result['rows'][0]['fair_value']==100
