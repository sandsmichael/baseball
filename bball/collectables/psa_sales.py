"""PSA actual-sale ingestion. No price-guide values, bids, or access-challenge bypass.

Registered spec pages are read as ordinary public HTML. A saved PSA sales export
can also be placed in the inbox when PSA requires an interactive browser session.
"""
from datetime import UTC, datetime
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin
import requests

from . import bowman_discounts as market, market_history as history


class PSAUnavailable(Exception):
    pass


def spec_id(url):
    match = re.fullmatch(r'https://(?:www\.)?psacard\.com/spec/psa/(\d+)/?', url)
    if not match:
        raise ValueError('Use an https://www.psacard.com/spec/psa/NUMBER link')
    return match[1]


def register(store, url, player_id=None, identity=None):
    spec = spec_id(url)
    with market.database(store) as db:
        db.execute('''INSERT INTO psa_sources(spec_id,url,player_id,identity) VALUES (?,?,?,?)
            ON CONFLICT(spec_id) DO UPDATE SET
            player_id=COALESCE(excluded.player_id,psa_sources.player_id),
            identity=COALESCE(excluded.identity,psa_sources.identity)''',
            (spec, url, player_id, json.dumps(identity) if identity else None))
    return spec


class SalesTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []; self.row = []; self.cell = None; self.link = None
        self.text = []; self.next_url = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'tr': self.row = []
        if tag in ('td', 'th'): self.cell = []; self.link = None
        if tag == 'a':
            if self.cell is not None: self.link = attrs.get('href')
            if 'next' in attrs.get('rel', '').split(): self.next_url = attrs.get('href')
    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append((' '.join(' '.join(self.cell).split()), self.link)); self.cell = None
        if tag == 'tr' and self.row: self.rows.append(self.row)


def sale_date(text):
    iso = history.timestamp(text)
    if iso is not None:
        return datetime.fromtimestamp(iso, UTC).isoformat()
    for pattern in ('%m/%d/%Y', '%Y-%m-%d', '%b %d, %Y', '%B %d, %Y'):
        try: return datetime.strptime(text.strip(), pattern).replace(tzinfo=UTC).isoformat()
        except ValueError: pass
    return None


def parse_page(html, url):
    parser = SalesTable(); parser.feed(html)
    body = ' '.join(parser.text)
    if any(x in body.lower() for x in ('just a moment', 'performing security verification', 'verify you are human')):
        raise PSAUnavailable('PSA requires interactive security verification; no sales imported')
    headers = None; sales = []
    for row in parser.rows:
        labels = [re.sub(r'[^a-z0-9]', '', cell[0].lower()) for cell in row]
        if any(x in labels for x in ('saledate', 'date', 'auctiondate')) and any(x in labels for x in ('price', 'saleprice', 'pricepaid', 'realizedprice')):
            headers = labels; continue
        if headers is None or len(row) != len(headers): continue
        cells = {key: value for key, value in zip(headers, row)}
        def field(*keys):
            return next((cells[key][0] for key in keys if key in cells), '')
        date = sale_date(field('saledate','date','auctiondate'))
        grade = field('grade','psagrade')
        if not date or not grade: continue
        price_text = field('saleprice','pricepaid','realizedprice','price')
        # Dollar-marked sale records only; currencies are never silently converted.
        if not re.fullmatch(r'(?:US\s*)?\$[\d,]+(?:\.\d{1,2})?', price_text.strip()): continue
        price = float(re.sub(r'[^\d.]', '', price_text))
        grade_match = re.fullmatch(r'(?:(?:PSA|GEM MT|MINT|NM-MT|NM|EX-MT|EX|VG-EX|VG|GOOD|FR|PR)\s*)?(10|[1-9](?:\.5)?)', grade.strip(), re.I)
        if not grade_match: continue
        link = next((urljoin(url, c[1]) for c in row if c[1]), url)
        cert = field('cert','certnumber','certificationnumber')
        venue = field('auctionhouse','marketplace','venue','auction')
        uid = field('saleid','lot','lotnumber') or hashlib.sha256(f'{date}|{grade}|{price}|{cert}|{link}'.encode()).hexdigest()[:24]
        sales.append(dict(id=uid, date=date, price=price, currency='USD', grade=float(grade_match[1]),
                          url=link, cert=cert or None, marketplace=venue or 'PSA Auction Prices Realized'))
    if headers is None:
        raise PSAUnavailable('PSA page has no readable actual-sales table; a saved sales export is required')
    next_url = urljoin(url, parser.next_url) if parser.next_url else None
    if next_url and not next_url.startswith('https://www.psacard.com/'):
        next_url = None
    return sales, body, next_url


def ingest(store, spec, player_id, ident, sales, source_url):
    if not player_id or not ident or any(ident.get(k) is None for k in ('year','set_name','issue','card_type','parallel')):
        raise PSAUnavailable('Map this PSA spec to an exact player, year, set, parallel and card number before importing')
    normalized = []
    for sale in sales:
        try:
            grade = float(sale['grade'])
            if grade < 1 or grade > 10 or (grade > 9 and grade != 10) or grade*2 != int(grade*2): raise ValueError()
            raw_price = sale['price']
            if isinstance(raw_price, str): raw_price = raw_price.replace('$','').replace(',','')
            price = float(raw_price)
            date = sale_date(sale['date'])
            if not date or not sale.get('id'): raise ValueError()
            identity = {**ident, 'grade': grade}
            normalized.append(dict(item_id=f"psa:{spec}:{sale['id']}", psa_sale_id=str(sale['id']), psa_spec_id=str(spec),
                player_id=str(player_id), title=sale.get('title') or f"{ident['year']} {ident['set_name']} {ident['issue']} PSA {grade:g}",
                grader='PSA', grade=grade, sold_at=date, sold_price=price, currency=sale.get('currency'),
                source='PSA Auction Prices Realized', source_url=source_url, url=sale.get('url') or source_url,
                original_url=sale.get('url'), marketplace=sale.get('marketplace'), cert=sale.get('cert'),
                original_sale_id=sale.get('original_sale_id'), verified_identity=identity,
                premium_included=sale.get('premium_included'), observation_kind='reported_sale'))
        except (ValueError, TypeError, KeyError):
            with market.database(store) as db:
                db.execute('INSERT OR REPLACE INTO import_issues VALUES (?,?,?,?)', ('psa', str(sale.get('id', hashlib.sha256(json.dumps(sale).encode()).hexdigest())), 'Incomplete or ambiguous PSA sale row', datetime.now(UTC).isoformat()))
    return history.import_sales(store, player_id, normalized, 'psa')


def import_inbox(store):
    root = store.path('collectables','bowman_discounts','psa-inbox').with_suffix('')
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for path in sorted(root.glob('*.json')):
        raw = path.read_bytes(); digest = hashlib.sha256(raw).hexdigest()
        if history.state(store, 'psa-file:'+digest).get('complete'): continue
        try:
            data = json.loads(raw)
            url = f"https://www.psacard.com/spec/psa/{data['spec_id']}"
            spec = register(store, url, str(data['player_id']), data['identity'])
            result = ingest(store, spec, str(data['player_id']), data['identity'], data['sales'], url)
            history.state(store,'psa-file:'+digest,{'complete':True, **result})
            with market.database(store) as db:
                db.execute("UPDATE psa_sources SET status='imported_export',error=NULL,checked_at=? WHERE spec_id=?",(datetime.now(UTC).isoformat(),spec))
            results.append(result)
        except (ValueError, KeyError, TypeError, PSAUnavailable) as exc:
            history.state(store,'psa-file:'+digest,{'complete':False,'error':str(exc),'file':path.name})
    return results


def refresh(store, backfill=False, limit=10, session=None):
    session = session or requests.Session()
    inbox = import_inbox(store)
    with market.database(store) as db:
        sources = list(db.execute("SELECT spec_id,url,player_id,identity,next_url FROM psa_sources WHERE status!='disabled' ORDER BY checked_at IS NOT NULL,checked_at LIMIT ?", (limit,)))
    results = []
    for spec, url, pid, identity_json, cursor in sources:
        requested = cursor if backfill and cursor else url
        now = datetime.now(UTC).isoformat()
        try:
            response = session.get(requested, timeout=25)
            # Keep the original response for replay/audit; never solve or bypass a challenge.
            folder = store.path('collectables','bowman_discounts','psa-pages').with_suffix('')
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f'{spec}-{hashlib.sha256(response.content).hexdigest()[:16]}.html').write_text(response.text)
            if response.status_code in (401,403,429):
                raise PSAUnavailable(f'PSA access unavailable (HTTP {response.status_code}); actual sales not refreshed')
            response.raise_for_status()
            rows, text, next_url = parse_page(response.text, requested)
            ident = json.loads(identity_json) if identity_json else None
            if ident:
                # Reject mismatched pages rather than trusting the URL mapping blindly.
                normalized = re.sub(r'[^a-z0-9]', '', text.lower())
                for value in (str(ident['year']), str(ident['issue']), *str(ident.get('player_name', '')).split(), str(ident.get('parallel', 'refractor'))):
                    if re.sub(r'[^a-z0-9]', '', value.lower()) not in normalized:
                        raise PSAUnavailable('PSA page identity does not match registered player/year/number/parallel')
            result = ingest(store, spec, pid, ident, rows, url)
            with market.database(store) as db:
                db.execute("UPDATE psa_sources SET status='ready',error=NULL,checked_at=?,next_url=? WHERE spec_id=?",(now,next_url,spec))
            results.append({'spec_id':spec,**result})
        except (requests.RequestException, PSAUnavailable, ValueError) as exc:
            with market.database(store) as db:
                db.execute("UPDATE psa_sources SET status='unavailable',error=?,checked_at=? WHERE spec_id=?",(str(exc),now,spec))
            results.append({'spec_id':spec,'error':str(exc)})
    return {'sources':results, 'exports':inbox}
