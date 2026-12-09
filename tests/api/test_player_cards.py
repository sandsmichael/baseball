from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.routers import player_cards
from bball.research import watchlist
from bball.storage import DataStore

REAL_WAR_PLAYERS = player_cards.cosmic.players


@pytest.fixture
def client(monkeypatch, tmp_path):
    store = DataStore(tmp_path)
    monkeypatch.setattr(player_cards, 'get_data', lambda: SimpleNamespace(store=store))
    player = dict(prospect_id='a', Name='Jane Doe', Team='SEA', Pos='SS', FV='50', Hit='40 / 60')
    for list_id in ('prospects', 'cards'):
        watchlist.save(store, 'a', dict(player=player, season=2026), list_id)
    watchlist.save(store, 'b', dict(player=dict(Name='John Smith', Team='NYY'), season=2026), 'cards')
    monkeypatch.setattr(player_cards.cosmic, 'players', lambda season, **kwargs: (2026, [player], dict(min_pa=400, min_ip=100)))
    with TestClient(app) as client:
        yield client


def listing(item_id, title, **kwargs):
    return dict(item_id=item_id, title=title, price=100, currency='USD', format='auction',
                end_time=(datetime.now(UTC)+timedelta(hours=2)).isoformat(), **kwargs)


def test_watchlist_population_union_and_membership(client):
    rows = client.get('/api/collectables/player-watchlist').json()['rows']
    assert [row['prospect_id'] for row in rows] == ['a', 'b']
    assert rows[0]['Hit'] == '40 / 60'
    assert len(client.get('/api/collectables/player-watchlist?list_id=prospects').json()['rows']) == 1
    assert client.get('/api/collectables/player-watchlist?list_id=missing').status_code == 404
    assert client.get('/api/collectables/player-watchlist/b?list_id=prospects').status_code == 404
    assert client.get('/api/collectables/topps-auctions/not-ranked').status_code == 404
    assert client.get('/api/collectables/topps-auctions/a?hours=3').status_code == 422


def test_topps_auction_matching(client, monkeypatch):
    rows = [listing('yes', 'Jane Doe Topps Auto rookie refractor /499 PSA 10'),
            listing('serial', 'Jane Doe Topps Autograph RC xfractor /99'),
            listing('wrong', 'John Doe Topps Auto rookie refractor'),
            listing('bowman', 'Jane Doe Bowman rookie refractor'),
            listing('non', 'Jane Doe Topps non-refractor RC'),
            listing('cup', 'Jane Doe Topps Auto rookie cup refractor'),
            listing('lot', 'Jane Doe Topps Auto rookie refractor lot of 3')]
    rows += [{**rows[0], 'item_id': 'fixed', 'format': 'fixed'},
             {**rows[0], 'item_id': 'expired', 'end_time': '2020-01-01T00:00:00Z'},
             {**rows[0], 'item_id': 'missing-end', 'end_time': None},
             {**rows[0], 'item_id': 'future', 'end_time': (datetime.now(UTC)+timedelta(days=10)).isoformat()}, rows[0]]
    rows += [listing('no-auto','Jane Doe Topps RC refractor /499'), listing('non-auto','Jane Doe Topps RC non-auto refractor /499'), listing('in-person','Jane Doe Topps RC Auto refractor /499 in person')]
    calls = []
    def search(self, query, **kwargs):
        calls.append((query, kwargs))
        return pd.DataFrame(rows)
    monkeypatch.setattr(player_cards.Ebay, 'search', search)
    result = client.get('/api/collectables/topps-auctions/a').json()
    assert [row['item_id'] for row in result['rows']] == ['yes', 'serial']
    assert result['rows'][0]['price_grade'] == 'psa10'
    assert '(auto,autos,autograph,autographs,autographed)' in calls[0][0]
    assert calls[0][1]['buying'] == 'auction'
    assert calls[0][1]['limit'] == 10000
    assert {r['item_id'] for r in client.get('/api/collectables/topps-auctions/a?hours=0').json()['rows']} == {'yes', 'serial', 'future'}


def test_watchlist_all_brands_types_and_grades(client, monkeypatch):
    rows = [listing('auto', 'Jane Doe 1st Bowman auto /499'), listing('sgc', 'Jane Doe Topps SGC 10'),
            {**listing('base', 'Jane Doe base card'), 'format': 'fixed', 'end_time': None},
            listing('wrong', 'John Doe base card'),
            {**listing('ended', 'Jane Doe auto'), 'end_time': '2020-01-01T00:00:00Z'}]
    def search(self, query, **kwargs):
        assert query == 'jane doe'
        assert 'buying' not in kwargs and 'graded' not in kwargs
        return pd.DataFrame(rows + [rows[0]])
    monkeypatch.setattr(player_cards.Ebay, 'search', search)
    response = client.get('/api/collectables/player-watchlist/a')
    assert response.status_code == 200
    assert [row['item_id'] for row in response.json()['rows']] == ['auto', 'sgc', 'base']


def test_rookie_year_review_preserves_unknowns_and_rejects_mismatch(client, monkeypatch):
    monkeypatch.setattr(player_cards.rookie_review, 'year_reference', lambda *args: dict(year=2024, sources=['https://example.com/checklist']))
    rows = [listing('right', '2024 Jane Doe Topps Auto RC refractor /99'),
            listing('wrong-year', '2025 Jane Doe Topps Auto RC refractor /99'),
            listing('details', 'Jane Doe Topps Auto RC refractor /99'),
            listing('unavailable', 'Jane Doe Topps Auto RC refractor /99'),
            listing('unnumbered', '2024 Jane Doe Topps Auto RC refractor')]
    monkeypatch.setattr(player_cards.Ebay, 'search', lambda *args, **kwargs: pd.DataFrame(rows))
    def item(self, item_id):
        if item_id == 'unavailable':
            raise player_cards.EbayError('offline')
        return {'specifics': {'Year Manufactured': '2024'}}
    monkeypatch.setattr(player_cards.Ebay, 'item', item)
    result = client.get('/api/collectables/topps-auctions/a').json()
    accepted = {row['item_id']: row for row in result['rows']}
    assert set(accepted) == {'right', 'wrong-year', 'details', 'unavailable'}
    assert accepted['right']['review']['year_verified']
    assert accepted['details']['review']['year_verified']
    assert not accepted['unavailable']['review']['year_verified']
    assert accepted['right']['review']['sources'] == ['https://example.com/checklist']
    assert result['review_summary']['unavailable'] == 1
    assert result['review_summary']['unverified'] == 2
    assert accepted['wrong-year']['review']['year_warning']
    monkeypatch.setattr(player_cards.rookie_review, 'year_reference', lambda *args: None)
    result = client.get('/api/collectables/topps-auctions/a').json()
    assert all(not row['review']['year_verified'] for row in result['rows'])


def test_saved_query_checks_do_not_impose_bowman_or_rookie_requirements():
    from bball.collectables.watchlist_review import review_listing, query_matches
    row = listing('one', '2024 Jane Doe Topps refractor /99 PSA 10')
    result = review_listing(row, '2024 Jane Doe Topps (refractor,xfractor) /99 -lot', True)
    assert all(check['passed'] for check in result['review']['checks'])
    assert not any('Rookie' in check['label'] or 'Bowman' in check['label'] for check in result['review']['checks'])
    assert not query_matches('Jane Doe -lot', 'Jane Doe card lot')
    result = review_listing(row, '2023 Jane Doe /50', False)
    assert not any(check['passed'] for check in result['review']['checks'])


def test_bowman_war_clone_uses_same_universe_and_bowman_checks(client, monkeypatch):
    assert client.get('/api/collectables/bowman-war-auctions').json() == client.get('/api/collectables/topps-auctions').json()
    assert client.get('/api/collectables/bowman-war-auctions/not-ranked').status_code == 404
    assert client.get('/api/collectables/bowman-war-auctions/a?hours=3').status_code == 422
    monkeypatch.setattr(player_cards.prospect_review, 'year_reference', lambda *args: dict(year=2020, sources=['https://example.com/bowman-checklist']))
    monkeypatch.setattr(player_cards.rookie_review, 'year_reference', lambda *args: pytest.fail('Bowman must not use rookie year'))
    base='2020 Jane Doe 1st Bowman Chrome Auto Refractor /250 PSA 10'
    rows=[listing('yes',base),listing('rare',base.replace('/250','/25')),listing('wrong-year',base.replace('2020','2024')),
          listing('topps','2024 Jane Doe Topps RC Auto Refractor /250 PSA 10'),listing('no-first',base.replace('1st ','')),
          listing('no-auto',base.replace('Auto','non-auto')),listing('lot',base+' lot of 3'),listing('unnumbered',base.replace('/250','')),
          listing('non-ref',base.replace('Refractor','non-refractor')),listing('person',base+' in person'),
          {**listing('fixed',base),'format':'fixed'}, {**listing('late',base),'end_time':(datetime.now(UTC)+timedelta(days=3)).isoformat()}]
    calls=[]
    def search(self,query,**kwargs):
        calls.append((query,kwargs));return pd.DataFrame(rows)
    monkeypatch.setattr(player_cards.Ebay,'search',search)
    response=client.get('/api/collectables/bowman-war-auctions/a?hours=24')
    assert response.status_code==200
    result=response.json()
    assert {r['item_id'] for r in result['rows']}=={'yes','rare'}
    assert all(r['review']['year_verified'] for r in result['rows'])
    assert 'Bowman (1st,first)' in calls[0][0] and '(auto,autos,autograph,autographs,autographed)' in calls[0][0]
    assert 'Topps' not in calls[0][0] and 'rookie' not in calls[0][0]
    assert calls[0][1]['buying']=='auction' and calls[0][1]['limit']==10000


@pytest.mark.parametrize('endpoint,card_type', [('topps-auctions', 'Topps RC'), ('bowman-war-auctions', '1st Bowman Chrome')])
def test_mlb_auction_print_runs(client, monkeypatch, endpoint, card_type):
    allowed = [499, 299, 250, 199, 99, 75, 50, 25, 10, 5, 1]
    rows = [listing(str(serial), f'Jane Doe {card_type} Auto Refractor /{serial}') for serial in allowed + [399, 150, 100, 30, 15, 3, 2]]
    monkeypatch.setattr(player_cards.Ebay, 'search', lambda *args, **kwargs: pd.DataFrame(rows))
    monkeypatch.setattr(player_cards.prospect_review, 'year_reference', lambda *args: None)
    monkeypatch.setattr(player_cards.rookie_review, 'year_reference', lambda *args: None)
    response = client.get(f'/api/collectables/{endpoint}/a')
    assert response.status_code == 200
    assert {row['serial'] for row in response.json()['rows']} == set(allowed)


def test_expanded_mlb_population_and_scan_membership(client, monkeypatch):
    from api.routers import cosmic
    def leaderboard(kind, **kwargs):
        assert kwargs['min_pa'] == kwargs['min_ip'] == 0
        count = 210 if kind == 'batting' else 85
        offset = 0 if kind == 'batting' else 1000
        return dict(season=2026, rows=[dict(IDfg=offset+i, Name=f'Player {offset+i}', WAR=count-i) for i in range(1, count+1)], min_pa=0, min_ip=0)
    monkeypatch.setattr(cosmic, 'leaderboard', leaderboard)
    monkeypatch.setattr(cosmic, 'players', REAL_WAR_PLAYERS)
    monkeypatch.setattr(player_cards, 'scan', lambda player, *args, **kwargs: {'player': player})
    for endpoint in ['bowman-war-auctions', 'topps-auctions']:
        rows = client.get(f'/api/collectables/{endpoint}').json()['rows']
        assert len(rows) == 275
        assert max(r.get('batting_rank', 0) for r in rows) == 200
        assert max(r.get('pitching_rank', 0) for r in rows) == 75
        for player_id in ['200', '1075']:
            assert client.get(f'/api/collectables/{endpoint}/{player_id}').status_code == 200
        for player_id in ['201', '1076']:
            assert client.get(f'/api/collectables/{endpoint}/{player_id}').status_code == 404
