from pathlib import Path
import json

from bball.storage import DataStore
from bball.collectables import courtyard_sales as cy, market_history as history, bowman_discounts as market

PLAYER={'prospect_id':'1','Name':'Jane Doe'}
URL='https://courtyard.io/prices/baseball/2024-topps-chrome-rookie-autographs/jane-doe-refractor-rajd'
TEXT='''# Jane Doe Refractor RAJD price guide
PSA 9 Courtyard price $9999
## PSA 9 price history
Nov 30, 2026 | $8000 | eBay
## PSA 9 sales
Latest 2 of 30 recorded sales · sign in for all
Date | Price | Source
Nov 30, 2026 | $100 | eBay
Nov 29, 2026 | $120 | PWCC
## PSA 10 sales
Nov 28, 2026 | $200 | eBay
## BGS 9.5 sales
Nov 27, 2026 | $300 | eBay
'''


def test_only_actual_psa_sales_and_no_grade_or_value_guide_mixing(tmp_path):
    store=DataStore(tmp_path);cy.sync_universe(store,2026,[PLAYER])
    result=cy.ingest(store,URL,TEXT,PLAYER)
    assert result['added']==3 and result['preview_limited']
    rows=history.sales(store,'1')
    assert {r['sold_price'] for r in rows}=={100,120,200}
    assert {r['grade'] for r in rows}=={9,10}
    assert all(r['verified_identity']['card_type']=='topps-rookie' for r in rows)
    assert cy.ingest(store,URL,TEXT,PLAYER)['added']==0
    assert cy.coverage(store,2026)['1']['covered']


def test_wrong_player_parallel_and_print_run_are_not_imported(tmp_path):
    import pytest
    store=DataStore(tmp_path)
    with pytest.raises(ValueError):cy.ingest(store,URL,TEXT,{'prospect_id':'2','Name':'John Doe'})
    with pytest.raises(ValueError):cy.ingest(store,URL.replace('-refractor-','-gold-refractor-'),TEXT,PLAYER)
    old=URL.replace('2024-topps-chrome-rookie-autographs','2013-bowman-chrome-prospects-autographs')
    with pytest.raises(ValueError):cy.ingest(store,old,TEXT,PLAYER)
    assert history.sales(store,'1')==[]


def test_future_sale_is_excluded_without_discarding_valid_sales(tmp_path):
    store=DataStore(tmp_path)
    result=cy.ingest(store,URL,TEXT.replace('Nov 30, 2026 | $100','Nov 30, 2099 | $100'),PLAYER)
    assert result['added']==2 and result['excluded']==1


def test_existing_import_ids_are_reused(tmp_path):
    store=DataStore(tmp_path)
    ident={'card_type':'topps-rookie','set_name':'Topps Chrome','parallel':'refractor','year':2024,'issue':'RAJD','grade':9}
    old=dict(item_id='history:original',verified_identity=ident,sold_at='2026-11-30T00:00:00+00:00',sold_price=100,
             marketplace='eBay',currency='USD',source='Courtyard historical sales',source_url=URL)
    history.import_sales(store,'1',[old])
    assert cy.ingest(store,URL,TEXT,PLAYER)['added']==2
    assert len(history.sales(store,'1'))==3


def test_universe_dynamic_growth_and_one_access_failure_does_not_clear_sales(tmp_path):
    store=DataStore(tmp_path);cy.sync_universe(store,2026,[PLAYER]);cy.ingest(store,URL,TEXT,PLAYER)
    calls=[]
    class Client:
        def get(self,url):calls.append(url);raise cy.Unavailable('HTTP 403')
    players=[PLAYER,{'prospect_id':'2','Name':'John Doe'}]
    result=cy.refresh(store,2026,players,client=Client())
    assert result['status']=='unavailable' and len(calls)==1
    coverage=cy.coverage(store,2026)
    assert len(coverage)==2 and coverage['1']['covered']
    assert coverage['2']['status']=='access_unavailable'
    assert len(history.sales(store,'1'))==3


def test_source_name_matching_and_no_other_colors():
    links=cy.discover_links(URL+' '+URL.replace('-refractor-','-gold-refractor-')+' '+URL.replace('jane-doe','john-doe'),PLAYER)
    assert links==[URL]
    assert cy.canonical(URL.replace('https://','https://www.'))==URL


def test_public_html_table_import(tmp_path):
    html='<html><h1>Jane Doe Refractor RAJD price guide</h1><h2>PSA 9 sales</h2><table><tr><td>Nov 30, 2026</td><td>$125</td><td>eBay</td></tr></table></html>'
    store=DataStore(tmp_path)
    assert cy.ingest(store,URL,html,PLAYER)['added']==1
    assert history.sales(store,'1')[0]['sold_price']==125


def test_new_bowman_sales_do_not_invent_a_first_mark(tmp_path):
    store=DataStore(tmp_path)
    url=URL.replace('2024-topps-chrome-rookie-autographs','2024-bowman-chrome-prospects-autographs')
    cy.ingest(store,url,TEXT,PLAYER)
    row=dict(item_id='active',title='2024 Bowman Chrome Jane Doe Auto /499 PSA 9',format='auction',price=50,currency='USD')
    assert market.evaluate('Jane Doe',[row],history.sales(store,'1'))['rows']==[]
    row['title']+=' 1st'
    assert len(market.evaluate('Jane Doe',[row],history.sales(store,'1'))['rows'])==1
