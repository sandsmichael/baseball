from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

import pandas as pd
import pytest

from bball.collectables import cards
from bball.collectables.ebay import CARD_SINGLES, Ebay, EbayAccessError, _aspect_filter, _filters, listing_row


class FakeResponse:
    def __init__(self, status: int, body: dict):
        self.status_code, self._body = status, body
        self.ok = status < 400
        self.text = str(body)

    def json(self):
        return self._body


class FakeSession:
    """Answers token POSTs and routes GETs by path prefix to queued responses."""

    def __init__(self, routes: dict[str, list[FakeResponse]]):
        self.routes, self.gets, self.token_calls = routes, [], 0

    def post(self, url, **_):
        self.token_calls += 1
        return FakeResponse(200, {'access_token': f'tok{self.token_calls}', 'expires_in': 7200})

    def get(self, url, params=None, **_):
        self.gets.append((url, params))
        for prefix, queue in self.routes.items():
            if prefix in url:
                return queue.pop(0) if len(queue) > 1 else queue[0]
        raise AssertionError(f'unexpected GET {url}')


def summary(item_id, title, price, *, auction=False, bid=None, bids=0, ship=4.0, fb=99.5, score=500, hours=None):
    s = {
        'itemId': f'v1|{item_id}|0', 'legacyItemId': str(item_id), 'title': title,
        'price': {'value': f'{price}', 'currency': 'USD'},
        'buyingOptions': ['AUCTION'] if auction else ['FIXED_PRICE', 'BEST_OFFER'],
        'seller': {'username': f's{item_id}', 'feedbackPercentage': str(fb), 'feedbackScore': score},
        'shippingOptions': [{'shippingCost': {'value': f'{ship}', 'currency': 'USD'}}],
        'itemWebUrl': f'https://www.ebay.com/itm/{item_id}', 'itemLocation': {'country': 'US'},
    }
    if auction:
        s |= {'bidCount': bids, 'currentBidPrice': {'value': f'{bid}', 'currency': 'USD'} if bid else None}
    if hours is not None:
        s['itemEndDate'] = (datetime.now(UTC) + timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    return s


def ebay(routes) -> tuple[Ebay, FakeSession]:
    session = FakeSession(routes)
    return Ebay('id', 'secret', session=session), session


# ── Title parsing ────────────────────────────────────────────────────────────

@pytest.mark.parametrize('title, grader, grade', [
    ('2018 Topps Chrome Shohei Ohtani RC #150 PSA 10 GEM MINT', 'PSA', 10.0),
    ('2011 Topps Update Mike Trout BGS 9.5 Gem Mint', 'BGS', 9.5),
    ('sgc 9 Mint 1989 Upper Deck Ken Griffey Jr', 'SGC', 9.0),
    ('2023 Bowman Chrome Jackson Holliday 1st Bowman Auto /99', None, None),
])
def test_parse_title_grades(title, grader, grade):
    parsed = cards.parse_title(title)
    assert (parsed['grader'], parsed['grade']) == (grader, grade)


def test_parse_title_flags():
    p = cards.parse_title('2023 Bowman Chrome Jackson Holliday 1st Bowman Auto Gold Refractor #/50')
    assert p['rookie'] and p['auto'] and p['serial'] == 50 and not p['lot']
    assert cards.parse_title('2018/19 Topps base')['serial'] is None
    assert cards.parse_title('Lot of 25 Mike Trout cards')['lot']
    assert cards.grader_code('Professional Sports Authenticator (PSA)') == 'PSA'
    assert cards.to_grade('Gem Mint 10') == 10.0


# ── Request building ─────────────────────────────────────────────────────────

def test_filters_and_aspects():
    f = _filters('auction', 10, None, True, None, True, True)
    assert f.split(',') == ['buyingOptions:{AUCTION}', 'price:[10..]', 'priceCurrency:USD', 'conditionIds:{2750}',
                            'returnsAccepted:true', 'itemLocationCountry:US']
    assert _filters(None, None, None, None, 2, False, False).startswith('itemEndDate:[..')
    a = _aspect_filter(CARD_SINGLES, 'psa', 10, {'Season': ['2018', '2019']})
    assert a.split(',') == [f'categoryId:{CARD_SINGLES}', 'Season:{2018|2019}',
                            'Professional Grader:{Professional Sports Authenticator (PSA)}', 'Grade:{10}']
    with pytest.raises(ValueError):
        _aspect_filter(None, 'PSA', None, None)
    with pytest.raises(ValueError):
        _filters('raffle', None, None, None, None, False, False)


# ── Parsing ──────────────────────────────────────────────────────────────────

def test_listing_row_auction_uses_current_bid():
    row = listing_row(summary(1, 'Ohtani PSA 9', 0.99, auction=True, bid=45.0, bids=7, ship=5.0, hours=3))
    assert row['format'] == 'auction' and row['price'] == 45.0 and row['total'] == 50.0 and row['bids'] == 7
    assert 2.9 < row['hours_left'] <= 3 and row['grade'] == 9.0
    fixed = listing_row(summary(2, 'Ohtani raw', 20.0))
    assert fixed['format'] == 'fixed' and fixed['best_offer'] and fixed['total'] == 24.0


# ── Client ───────────────────────────────────────────────────────────────────

def test_search_pages_until_limit_and_caches_token():
    page1 = {'total': 250, 'itemSummaries': [summary(i, f'card {i}', 10) for i in range(200)]}
    page2 = {'total': 250, 'itemSummaries': [summary(i, f'card {i}', 10) for i in range(200, 250)]}
    client, session = ebay({'item_summary/search': [FakeResponse(200, page1), FakeResponse(200, page2)]})
    df = client.search('trout', grader='PSA', grade=10, limit=1000)
    assert len(df) == 250 and session.token_calls == 1
    (_, p1), (_, p2) = session.gets
    assert (p1['offset'], p1['limit'], p2['offset']) == (0, 200, 200)
    assert 'Grade:{10}' in unquote(p1['aspect_filter']) and p1['category_ids'] == CARD_SINGLES


def test_retries_once_on_expired_token():
    client, session = ebay({'item_summary/search': [FakeResponse(401, {}), FakeResponse(200, {'total': 0})]})
    assert client.search('x').empty and session.token_calls == 2


def test_missing_credentials():
    client = Ebay(session=FakeSession({}))
    client.client_id = client.client_secret = None
    with pytest.raises(EbayAccessError, match='not configured'):
        client.search('x')


def test_item_detail_prefers_item_specifics():
    raw = summary(9, 'Ohtani rookie card', 300) | {
        'localizedAspects': [{'name': 'Grade', 'value': '10'},
                             {'name': 'Professional Grader', 'value': 'Professional Sports Authenticator (PSA)'}],
        'returnTerms': {'returnsAccepted': True, 'returnPeriod': {'value': 30}},
        'estimatedAvailabilities': [{'estimatedAvailableQuantity': 1}],
    }
    client, session = ebay({'get_item_by_legacy_id': [FakeResponse(200, raw)]})
    item = client.item(9)
    assert (item['grader'], item['grade'], item['return_days']) == ('PSA', 10.0, 30)
    assert session.gets[0][1] == {'legacy_item_id': 9}


def test_sold_without_access_falls_back_to_asking_comps():
    asks = {'total': 3, 'itemSummaries': [summary(i, 'Ohtani PSA 10', p) for i, p in enumerate([96, 100, 104])]}
    denied = FakeResponse(403, {'errors': [{'message': 'Insufficient permissions'}]})
    client, _ = ebay({'marketplace_insights': [denied], 'item_summary/search': [FakeResponse(200, asks)]})
    with pytest.raises(EbayAccessError, match='requires approval'):
        client.sold('ohtani')
    comps, source = client.comps('ohtani', grader='PSA')
    assert source == 'asking' and comps['comp_price'].tolist() == [100.0, 104.0, 108.0]


def test_refinements():
    body = {'total': 10, 'refinement': {'aspectDistributions': [{
        'localizedAspectName': 'Grade',
        'aspectValueDistributions': [{'localizedAspectValue': '9', 'matchCount': 3},
                                     {'localizedAspectValue': '10', 'matchCount': 7}]}]}}
    client, _ = ebay({'item_summary/search': [FakeResponse(200, body)]})
    grades = client.refinements('ohtani')['Grade']
    assert grades['value'].tolist() == ['10', '9']


# ── Valuation ────────────────────────────────────────────────────────────────

def test_score_and_filter_deals():
    sold = pd.DataFrame([listing_row(summary(i, t, p, ship=0)) for i, (t, p) in enumerate([
        ('Ohtani PSA 10', 100), ('Ohtani PSA 10', 110), ('Ohtani PSA 10', 90),
        ('Ohtani raw', 20), ('Ohtani raw', 22), ('Ohtani raw', 18), ('Ohtani BGS 9.5', 70)])])
    comps = sold.assign(comp_price=sold['total'])
    listings = pd.DataFrame([listing_row(s) for s in [
        summary(10, 'Ohtani PSA 10', 66, ship=4),           # 70 vs 100 → 30% off
        summary(11, 'Ohtani PSA 10', 66, ship=4, fb=91),    # weak seller
        summary(12, 'Ohtani raw', 19, ship=0),              # 5% off
        summary(13, 'Ohtani BGS 9.5', 10, ship=0),          # 1 comp → no market value
        summary(14, 'Lot of 10 Ohtani PSA 10', 50, ship=0),  # lot
    ]])
    scored = cards.score_listings(listings, comps)
    assert scored.loc[0, 'market_value'] == 100 and scored.loc[0, 'discount'] == 0.3
    assert pd.isna(scored.loc[3, 'market_value'])
    deals = cards.good_listings(scored, min_discount=0.2)
    assert deals['item_id'].tolist() == ['v1|10|0']


def test_find_deals_end_to_end():
    asks = {'total': 4, 'itemSummaries': [summary(i, 'Ohtani PSA 10', p, ship=0) for i, p in
                                          enumerate([60, 100, 100, 100])]}
    client, _ = ebay({'marketplace_insights': [FakeResponse(403, {})],
                      'item_summary/search': [FakeResponse(200, asks)]})
    deals = client.find_deals('ohtani psa 10', min_discount=0.25)
    assert deals['total'].tolist() == [60.0] and deals.loc[0, 'comp_source'] == 'asking'
