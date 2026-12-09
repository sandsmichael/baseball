"""Read-only eBay client for finding baseball card listings worth buying.

Built on eBay's REST Buy APIs with an application (client-credentials) token:

- **Browse API**: active listings, auctions (current bid, bid count, end time), item details and
  aspect refinements (players, sets, graders, grades in a result set).
- **Marketplace Insights API**: sold listings from the last 90 days. eBay grants it only on
  application, so :meth:`Ebay.sold` raises :class:`EbayAccessError` until the keyset is approved,
  and :meth:`Ebay.comps` falls back to active fixed-price asking prices.

Credentials come from ``EBAY_CLIENT_ID`` / ``EBAY_CLIENT_SECRET`` (eBay's "App ID" / "Cert ID"),
in the environment or the repo ``.env``::

    ebay = Ebay()
    ebay.auctions_ending('Shohei Ohtani 2018 Topps Chrome rookie', hours=12, grader='PSA')
    ebay.find_deals('Gunnar Henderson Bowman Chrome auto', min_discount=0.25)
"""
from __future__ import annotations

import base64
import logging
import re
import time
from datetime import UTC, datetime, timedelta

import pandas as pd
import requests

from bball import config
from bball.collectables import cards

log = logging.getLogger(__name__)

API = {False: 'https://api.ebay.com', True: 'https://api.sandbox.ebay.com'}
BROWSE_SCOPE = 'https://api.ebay.com/oauth/api_scope'
INSIGHTS_SCOPE = 'https://api.ebay.com/oauth/api_scope/buy.marketplace.insights'

CARD_SINGLES = 261328  # Sports Mem, Cards & Fan Shop > Sports Trading Cards > Trading Card Singles
CONDITION_IDS = {True: 2750, False: 4000}  # trading-card condition ids: graded / ungraded
BUYING = {'auction': 'AUCTION', 'fixed': 'FIXED_PRICE', 'best_offer': 'BEST_OFFER'}
SORT = {'best': None, 'price': 'price', '-price': '-price', 'ending': 'endingSoonest', 'newest': 'newlyListed'}
PAGE_SIZE = 200  # Browse API maximum per request
MAX_OFFSET = 10_000  # Browse API won't page past this
BATCH_SIZE = 20  # getItems maximum


class EbayError(RuntimeError):
    """An eBay API call failed."""


class EbayAccessError(EbayError):
    """Missing credentials, or the keyset lacks access to an API (e.g. Marketplace Insights)."""


class Ebay:
    """Read-only eBay Buy API client tuned for trading cards (US marketplace by default)."""

    def __init__(self, client_id: str | None = None, client_secret: str | None = None,
                 marketplace: str = 'EBAY_US', sandbox: bool = False,
                 session: requests.Session | None = None):
        self.client_id = client_id or config.secret('EBAY_CLIENT_ID', 'EBAY_APP_ID')
        self.client_secret = client_secret or config.secret('EBAY_CLIENT_SECRET', 'EBAY_CERT_ID')
        self.marketplace = marketplace
        self.base = API[sandbox]
        self.session = session or requests.Session()
        self._tokens: dict[str, tuple[str, float]] = {}  # scope -> (token, expires_at)

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    # ── Transport ────────────────────────────────────────────────────────────

    def _token(self, scope: str) -> str:
        """Application access token for ``scope``, cached until a minute before it expires."""
        token, expires = self._tokens.get(scope, ('', 0.0))
        if token and time.time() < expires:
            return token
        if not self.configured:
            raise EbayAccessError('eBay credentials not configured: set EBAY_CLIENT_ID and EBAY_CLIENT_SECRET')
        basic = base64.b64encode(f'{self.client_id}:{self.client_secret}'.encode()).decode()
        resp = self.session.post(f'{self.base}/identity/v1/oauth2/token', timeout=30,
                                 headers={'Authorization': f'Basic {basic}',
                                          'Content-Type': 'application/x-www-form-urlencoded'},
                                 data={'grant_type': 'client_credentials', 'scope': scope})
        if not resp.ok:
            raise EbayAccessError(f'eBay token request failed ({resp.status_code}): {_error_text(resp)}')
        body = resp.json()
        self._tokens[scope] = (body['access_token'], time.time() + body.get('expires_in', 7200) - 60)
        return body['access_token']

    def _get(self, path: str, params: dict | None = None, scope: str = BROWSE_SCOPE) -> dict:
        """GET a Buy API path; retries once with a fresh token on 401."""
        for attempt in range(2):
            resp = self.session.get(f'{self.base}{path}', params=params, timeout=30, headers={
                'Authorization': f'Bearer {self._token(scope)}',
                'X-EBAY-C-MARKETPLACE-ID': self.marketplace,
            })
            if resp.status_code == 401 and attempt == 0:
                self._tokens.pop(scope, None)
                continue
            if resp.status_code == 403:
                raise EbayAccessError(f'eBay denied access to {path}: {_error_text(resp)}')
            if not resp.ok:
                raise EbayError(f'eBay {path} returned {resp.status_code}: {_error_text(resp)}')
            return resp.json()
        raise EbayError(f'eBay {path}: unauthorized')

    # ── Active listings ──────────────────────────────────────────────────────

    def search(self, query: str | None = None, *, category_id: int | None = CARD_SINGLES,
               buying: str | None = None, min_price: float | None = None, max_price: float | None = None,
               graded: bool | None = None, grader: str | None = None, grade: str | float | None = None,
               aspects: dict[str, str | list[str]] | None = None, ending_within_hours: float | None = None,
               returns_accepted: bool = False, us_only: bool = True, sort: str = 'best',
               limit: int = 50) -> pd.DataFrame:
        """Active listings as one row each (see :func:`listing_row` for columns).

        ``buying``: 'auction', 'fixed' or 'best_offer'. ``graded`` filters on the card condition;
        ``grader`` / ``grade`` (e.g. 'PSA', 10) use the category's item specifics. ``aspects`` adds
        other item specifics, e.g. ``{'Player/Athlete': 'Mike Trout', 'Season': '2011'}``.
        ``sort``: 'best', 'price', '-price', 'ending' or 'newest'. Pages until ``limit`` rows.
        """
        if sort not in SORT:
            raise ValueError(f'sort must be one of {list(SORT)}')
        params = {
            'q': query,
            'category_ids': category_id,
            'filter': _filters(buying, min_price, max_price, graded, ending_within_hours, returns_accepted, us_only),
            'aspect_filter': _aspect_filter(category_id, grader, grade, aspects),
            'sort': SORT[sort],
        }
        rows = []
        for page in self._pages('/buy/browse/v1/item_summary/search', params, limit):
            rows += [listing_row(s) for s in page.get('itemSummaries', [])]
        return _frame(rows)

    def _pages(self, path: str, params: dict, limit: int, scope: str = BROWSE_SCOPE):
        """Yield result pages until ``limit`` items, the last page, or eBay's offset cap."""
        params = {k: v for k, v in params.items() if v not in (None, '')}
        offset = 0
        while offset < min(limit, MAX_OFFSET):
            size = min(PAGE_SIZE, limit - offset)
            page = self._get(path, {**params, 'limit': size, 'offset': offset}, scope)
            yield page
            offset += size
            if offset >= page.get('total', 0):
                break

    def auctions_ending(self, query: str | None = None, hours: float = 24, **filters) -> pd.DataFrame:
        """Auctions ending within ``hours``, soonest first (any :meth:`search` filter applies)."""
        return self.search(query, buying='auction', ending_within_hours=hours, sort='ending', **filters)

    def item(self, item_id: str | int) -> dict:
        """Full detail for one listing: the :func:`listing_row` fields plus item specifics, all
        images, description, quantity, returns and auction state (reserve met, bidders, next bid).

        Accepts a REST id (``v1|123456789|0``) or the numeric id shown on ebay.com.
        """
        if str(item_id).isdigit():
            raw = self._get('/buy/browse/v1/item/get_item_by_legacy_id', {'legacy_item_id': item_id})
        else:
            raw = self._get(f'/buy/browse/v1/item/{item_id}')
        return item_detail(raw)

    def items(self, item_ids: list[str]) -> pd.DataFrame:
        """Listing rows for many REST item ids (fetched 20 at a time); useful to re-check watched auctions."""
        rows = []
        for i in range(0, len(item_ids), BATCH_SIZE):
            batch = ','.join(item_ids[i:i + BATCH_SIZE])
            rows += [listing_row(it) for it in self._get('/buy/browse/v1/item/', {'item_ids': batch}).get('items', [])]
        return _frame(rows)

    def refinements(self, query: str | None = None, *, category_id: int | None = CARD_SINGLES,
                    buying: str | None = None, min_price: float | None = None, max_price: float | None = None,
                    graded: bool | None = None, us_only: bool = True) -> dict[str, pd.DataFrame]:
        """How the matching listings break down by item specific (Player, Set, Grade, Season, ...):
        ``{aspect: DataFrame[value, count]}``, largest first. Handy for building precise searches."""
        params = {
            'q': query, 'category_ids': category_id, 'fieldgroups': 'ASPECT_REFINEMENTS', 'limit': 1,
            'filter': _filters(buying, min_price, max_price, graded, None, False, us_only),
        }
        raw = self._get('/buy/browse/v1/item_summary/search', {k: v for k, v in params.items() if v})
        out = {}
        for aspect in raw.get('refinement', {}).get('aspectDistributions', []):
            values = [(v.get('localizedAspectValue'), v.get('matchCount', 0))
                      for v in aspect.get('aspectValueDistributions', [])]
            out[aspect['localizedAspectName']] = (pd.DataFrame(values, columns=['value', 'count'])
                                                  .sort_values('count', ascending=False, ignore_index=True))
        return out

    # ── Sold listings & comps ────────────────────────────────────────────────

    def sold(self, query: str | None = None, *, category_id: int | None = CARD_SINGLES,
             min_price: float | None = None, max_price: float | None = None, graded: bool | None = None,
             grader: str | None = None, grade: str | float | None = None,
             aspects: dict[str, str | list[str]] | None = None, limit: int = 200) -> pd.DataFrame:
        """Sales from the last 90 days via Marketplace Insights (needs eBay's approval for the keyset).

        Columns: item_id, title, sold_price, currency, sold_at, quantity_sold, condition, grader, grade,
        rookie, auto, serial, lot, url, image_url.
        """
        params = {
            'q': query,
            'category_ids': category_id,
            'filter': _filters(None, min_price, max_price, graded, None, False, False),
            'aspect_filter': _aspect_filter(category_id, grader, grade, aspects),
        }
        rows = []
        try:
            for page in self._pages('/buy/marketplace_insights/v1_beta/item_sales/search', params, limit,
                                    INSIGHTS_SCOPE):
                rows += [sale_row(s) for s in page.get('itemSales', [])]
        except EbayAccessError as e:
            raise EbayAccessError(f'{e} (Marketplace Insights requires approval from eBay)') from e
        return _frame(rows, sort='sold_at', ascending=False)

    def comps(self, query: str | None = None, **filters) -> tuple[pd.DataFrame, str]:
        """Price comparables for valuing listings: ``(rows with a 'comp_price' column, source)``.

        Uses recent sales when Marketplace Insights is available (``source='sold'``), otherwise
        active fixed-price listings (``source='asking'``, which runs high: unsold asks included).
        Multi-card lots are dropped.
        """
        keep = ('category_id', 'min_price', 'max_price', 'graded', 'grader', 'grade', 'aspects')
        filters = {k: v for k, v in filters.items() if k in keep}
        try:
            df, source, price = self.sold(query, **filters), 'sold', 'sold_price'
        except EbayAccessError as e:
            log.info('Sold comps unavailable, using asking prices: %s', e)
            df, source, price = self.search(query, buying='fixed', limit=200, **filters), 'asking', 'total'
        if df.empty:
            return df.assign(comp_price=pd.Series(dtype=float)), source
        return df[~df['lot']].assign(comp_price=df[price]).reset_index(drop=True), source

    def find_deals(self, query: str, *, min_discount: float = 0.2, min_comps: int = 3,
                   min_feedback_pct: float = 98.0, min_feedback_score: int = 50, limit: int = 200,
                   **filters) -> pd.DataFrame:
        """Listings priced at least ``min_discount`` below the market value of the same grade.

        Market value is the median comp price per grade bucket (e.g. 'PSA 10', 'raw'; see
        :func:`cards.score_listings`). Lots and weak sellers are excluded. Auction prices are
        *current* bids, so late auctions with few bids are the useful ones. Best deals first.
        """
        listings = self.search(query, limit=limit, **filters)
        comps, source = self.comps(query, **filters)
        scored = cards.score_listings(listings, comps, min_comps=min_comps)
        deals = cards.good_listings(scored, min_discount, min_feedback_pct, min_feedback_score)
        return deals.assign(comp_source=source)


# ── Request builders ─────────────────────────────────────────────────────────

def _filters(buying: str | None, min_price: float | None, max_price: float | None, graded: bool | None,
             ending_within_hours: float | None, returns_accepted: bool, us_only: bool) -> str:
    """Browse API ``filter`` string."""
    parts = []
    if buying:
        if buying not in BUYING:
            raise ValueError(f'buying must be one of {list(BUYING)}')
        parts.append(f'buyingOptions:{{{BUYING[buying]}}}')
    if min_price is not None or max_price is not None:
        lo = '' if min_price is None else f'{min_price:g}'
        hi = '' if max_price is None else f'{max_price:g}'
        parts += [f'price:[{lo}..{hi}]', 'priceCurrency:USD']
    if graded is not None:
        parts.append(f'conditionIds:{{{CONDITION_IDS[graded]}}}')
    if ending_within_hours is not None:
        end = datetime.now(UTC) + timedelta(hours=ending_within_hours)
        parts.append(f'itemEndDate:[..{end:%Y-%m-%dT%H:%M:%SZ}]')
    if returns_accepted:
        parts.append('returnsAccepted:true')
    if us_only:
        parts.append('itemLocationCountry:US')
    return ','.join(parts)


def _aspect_filter(category_id: int | None, grader: str | None, grade: str | float | None,
                   aspects: dict[str, str | list[str]] | None) -> str | None:
    """Browse API ``aspect_filter`` (item specifics); eBay requires a category for it."""
    specifics = dict(aspects or {})
    if grader:
        specifics['Professional Grader'] = cards.GRADER_NAMES.get(grader.upper(), grader)
    if grade is not None:
        specifics['Grade'] = f'{float(grade):g}'
    if not specifics:
        return None
    if category_id is None:
        raise ValueError('grader / grade / aspects filters need a category_id')
    terms = [f'{name}:{{{"|".join(v if isinstance(v, list) else [v])}}}' for name, v in specifics.items()]
    return ','.join([f'categoryId:{category_id}', *terms])


# ── Response parsing ─────────────────────────────────────────────────────────

def _money(obj: dict | None) -> float | None:
    return float(obj['value']) if obj and obj.get('value') is not None else None


def _when(text: str | None) -> pd.Timestamp | None:
    return pd.Timestamp(text) if text else None


def _shipping(summary: dict) -> float | None:
    """Cheapest fixed shipping cost; None when only calculated shipping is offered."""
    costs = [_money(o.get('shippingCost')) for o in summary.get('shippingOptions', [])]
    costs = [c for c in costs if c is not None]
    return min(costs) if costs else None


def listing_row(summary: dict) -> dict:
    """Flatten a Browse item summary/item into one row.

    ``price`` is the current bid for auctions (falling back to the start price) and the
    buy-it-now price otherwise; ``total`` adds the cheapest shipping. Card attributes
    (grader, grade, rookie, auto, serial, lot) are parsed from the title.
    """
    options = summary.get('buyingOptions', [])
    auction = 'AUCTION' in options
    price = (_money(summary.get('currentBidPrice')) if auction else None) or _money(summary.get('price'))
    shipping = _shipping(summary)
    end = _when(summary.get('itemEndDate'))
    seller = summary.get('seller', {})
    return {
        'item_id': summary.get('itemId'),
        'legacy_id': summary.get('legacyItemId'),
        'title': summary.get('title', ''),
        'format': 'auction' if auction else 'fixed',
        'best_offer': 'BEST_OFFER' in options,
        'buy_now': auction and 'FIXED_PRICE' in options,
        'price': price,
        'shipping': shipping,
        'total': None if price is None else price + (shipping or 0.0),
        'currency': (summary.get('currentBidPrice') or summary.get('price') or {}).get('currency'),
        'bids': summary.get('bidCount', 0 if auction else None),
        'end_time': end,
        'hours_left': None if end is None else round((end - pd.Timestamp.now(tz='UTC')).total_seconds() / 3600, 2),
        'listed_at': _when(summary.get('itemCreationDate')),
        'condition': summary.get('condition'),
        'seller': seller.get('username'),
        'seller_feedback_pct': float(seller['feedbackPercentage']) if seller.get('feedbackPercentage') else None,
        'seller_feedback_score': seller.get('feedbackScore'),
        'top_rated': bool(summary.get('topRatedBuyingExperience')),
        'location': summary.get('itemLocation', {}).get('country'),
        'url': summary.get('itemWebUrl'),
        'image_url': summary.get('image', {}).get('imageUrl'),
        **cards.parse_title(summary.get('title', '')),
    }


def item_detail(item: dict) -> dict:
    """:func:`listing_row` plus the extra fields getItem returns."""
    specifics = {a['name']: a['value'] for a in item.get('localizedAspects', [])}
    images = [item.get('image', {}).get('imageUrl'), *(i.get('imageUrl') for i in item.get('additionalImages', []))]
    available = (item.get('estimatedAvailabilities') or [{}])[0]
    returns = item.get('returnTerms', {})
    row = listing_row(item)
    # Item specifics beat title parsing when the seller filled them in.
    if grade := specifics.get('Grade'):
        row['grade'] = cards.to_grade(grade) or row['grade']
    if grader := specifics.get('Professional Grader'):
        row['grader'] = cards.grader_code(grader) or row['grader']
    return {
        **row,
        'specifics': specifics,
        'images': [i for i in images if i],
        'description': item.get('shortDescription') or re.sub(r'<[^>]+>', ' ', item.get('description', '')).strip(),
        'quantity_available': available.get('estimatedAvailableQuantity'),
        'quantity_sold': available.get('estimatedSoldQuantity'),
        'returns_accepted': returns.get('returnsAccepted'),
        'return_days': returns.get('returnPeriod', {}).get('value'),
        'reserve_met': item.get('reservePriceMet'),
        'unique_bidders': item.get('uniqueBidderCount'),
        'min_next_bid': _money(item.get('minimumPriceToBid')),
    }


def sale_row(sale: dict) -> dict:
    """Flatten a Marketplace Insights item sale."""
    return {
        'source_provider': 'ebay_marketplace_insights',
        'observation_kind': 'confirmed_sale',
        'item_id': sale.get('itemId'),
        'title': sale.get('title', ''),
        'sold_price': _money(sale.get('lastSoldPrice')),
        'currency': (sale.get('lastSoldPrice') or {}).get('currency'),
        'sold_at': _when(sale.get('lastSoldDate')),
        'quantity_sold': sale.get('totalSoldQuantity'),
        'condition': sale.get('condition'),
        'url': sale.get('itemWebUrl'),
        'image_url': sale.get('image', {}).get('imageUrl'),
        **cards.parse_title(sale.get('title', '')),
    }


def _frame(rows: list[dict], sort: str | None = None, ascending: bool = True) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if sort and not df.empty:
        df = df.sort_values(sort, ascending=ascending, ignore_index=True)
    return df


def _error_text(resp: requests.Response) -> str:
    try:
        errors = resp.json().get('errors') or [resp.json()]
        return '; '.join(str(e.get('longMessage') or e.get('message') or e.get('error_description') or e)
                         for e in errors)
    except ValueError:
        return resp.text[:200]
