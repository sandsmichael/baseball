"""Auditable /250, /299 and /499 price observations; card grades never borrow another grade's value."""
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
import json
import math
import re
import sqlite3
from statistics import median

from . import cards, cosmic_prices, prospect_review, rookie_review


@contextmanager
def database(store):
    path = store.path('collectables', 'bowman_discounts', 'market').with_suffix('.sqlite3')
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS scans (player_id TEXT, season INTEGER, as_of TEXT, snapshot TEXT, PRIMARY KEY(player_id, season))')
        db.execute('CREATE TABLE IF NOT EXISTS observations (player_id TEXT, source TEXT, item_id TEXT, as_of TEXT, payload TEXT, PRIMARY KEY(player_id, source, item_id, as_of))')
        db.execute('CREATE TABLE IF NOT EXISTS rc_logo_reviews (item_id TEXT PRIMARY KEY, payload TEXT)')
        from .market_history import initialize
        initialize(db)
        yield db


def read_all(store, season):
    with database(store) as db:
        snapshots = {key: json.loads(value) for key, value in db.execute('SELECT player_id, snapshot FROM scans WHERE season=?', (season,))}
        logos = {key: json.loads(value) for key, value in db.execute('SELECT item_id, payload FROM rc_logo_reviews')}
    for snapshot in snapshots.values():
        for row in snapshot['rows']:
            if row.get('card_type') == 'topps-rookie':
                previous = row.get('card_review') or {}
                row['rc_logo_review'] = logos.get(row['item_id'])
                row['card_review'] = rookie_review.review_listing(row, {'year': previous.get('expected_year'), 'sources': previous.get('sources', [])})
    return snapshots


def save(store, player_id, season, snapshot, observations):
    with database(store) as db:
        for source, row in observations:
            if row.get('item_id'):
                db.execute('INSERT OR IGNORE INTO observations VALUES (?, ?, ?, ?, ?)',
                           (player_id, source, row['item_id'], snapshot['fetched_at'], json.dumps(row, allow_nan=False)))
        db.execute('''INSERT INTO scans VALUES (?, ?, ?, ?) ON CONFLICT(player_id, season) DO UPDATE SET
            as_of=excluded.as_of, snapshot=excluded.snapshot WHERE excluded.as_of >= scans.as_of''',
                   (player_id, season, snapshot['fetched_at'], json.dumps(snapshot, allow_nan=False)))


def historical_sales(store, player_id):
    path = store.path('collectables', 'bowman_discounts', 'historical-sales').with_suffix('.json')
    if not path.exists():
        return []
    payload = json.loads(path.read_text())
    return [row for row in payload.get('sales', []) if row.get('player_id') == player_id]


IDENTITY_FIELDS = ('card_type', 'set_name', 'parallel', 'serial', 'year', 'grade', 'issue')


def complete_identity(ident):
    return {'card_type': 'bowman-first', 'set_name': 'Bowman Chrome 1st', 'parallel': 'refractor', 'serial': 499, **ident}


def topps_candidate(title, name):
    text = prospect_review.normalize(title)
    words = set(text.split())
    return (all(word in words for word in prospect_review.normalize(name).split())
            and 'topps' in words and 'bowman' not in words
            and bool(words & {'rookie', 'rc'}) and prospect_review.autograph_mark(title)
            and not prospect_review.in_person(title)
            and not re.search(r'\b(?:non|not|no)\s*(?:rc|rookie)\b|\brookie cup\b|\bnonrookie\b|\bnonrc\b', text))


def topps_set(title):
    text = prospect_review.normalize(title)
    # Longest/specific sets first: Chrome Update and Chrome must never share a value.
    for words, label in [
        ('stadium club chrome', 'Topps Stadium Club Chrome'),
        ('chrome platinum anniversary', 'Topps Chrome Platinum Anniversary'),
        ('chrome update sapphire', 'Topps Chrome Update Sapphire'),
        ('chrome sapphire update', 'Topps Chrome Update Sapphire'),
        ('update chrome sapphire', 'Topps Chrome Update Sapphire'),
        ('chrome sapphire', 'Topps Chrome Sapphire'),
        ('chrome black', 'Topps Chrome Black'),
        ('cosmic chrome', 'Topps Cosmic Chrome'),
        ('chrome update', 'Topps Chrome Update'),
        ('update chrome', 'Topps Chrome Update'),
        ('chrome upd', 'Topps Chrome Update'),
        ('chrome logofractor', 'Topps Chrome Logofractor'),
        ('chrome', 'Topps Chrome'),
        ('finest', 'Topps Finest'), ('pristine', 'Topps Pristine'),
        ('inception', 'Topps Inception'), ('heritage', 'Topps Heritage'),
        ('stadium club', 'Topps Stadium Club'), ('tribute', 'Topps Tribute'),
    ]:
        if words in text:
            return label
    return None


def identity(row, name, references=(), rookie_reference=None):
    title = row.get('title', '')
    parsed = cards.parse_title(title)
    year = prospect_review.listing_year(row)
    topps = topps_candidate(title, name)
    serial = cosmic_prices.serial_number(title)
    variant_text = prospect_review.normalize(title).replace('chrome black', 'chrome').replace('chrome sapphire', 'chrome').replace('chrome logofractor', 'chrome')
    variants = re.findall(r'\b(?:wave|raywave|speckle|shimmer|purple|blue|green|gold|orange|red|pink|yellow|aqua|fuchsia|black|negative|xfractor|atomic|refractorless)\b', variant_text)
    parallel = ' '.join(sorted(set(variants))) or ('refractor' if serial == 499 else 'unspecified')
    matching_refs = [r for r in references if r['year'] == year and r.get('card_type', 'bowman-first') == 'bowman-first'
                     and r.get('serial', 499) == serial and r.get('parallel', 'refractor') == parallel]
    reference = matching_refs[0] if len({r.get('issue') for r in matching_refs}) == 1 else None
    claimed_first = prospect_review.candidate(title, name)
    referenced_first = reference is not None and reference.get('first_verified', True) and prospect_review.candidate(title + ' 1st', name)
    if (not (topps or claimed_first or referenced_first) or serial not in (250, 299, 499)
            or parsed['lot'] or re.search(r'\b(reprint|custom|facsimile|replica|digital|dual|triple)\b', title, re.I)):
        return None
    if not topps and serial == 499 and re.search(r'\b(shimmer|wave|speckle|sapphire|mega|mojo|paper|mini|refractorless|sterling|atomic|retrofractor|purple|blue|green|gold|orange|red|pink|yellow|aqua|fuchsia|black)\b', title, re.I):
        return None
    if not topps and re.search(r'\b(sapphire|mega|mojo|paper|mini|sterling|retrofractor)\b', title, re.I):
        return None
    if len({float(m[2]) for m in cards._GRADE.finditer(title) if m[1].upper() == 'PSA'}) > 1:
        return None
    grade = row.get('grade') if row.get('grade') is not None else parsed['grade']
    grader = row.get('grader') or parsed['grader']
    if (grader != 'PSA' or not isinstance(grade, (int, float)) or not 1 <= grade <= 10
            or grade * 2 != int(grade * 2) or (grade > 9 and grade != 10)
            or (parsed['grader'] and (parsed['grader'] != grader or parsed['grade'] != grade))
            or re.search(r'\b(?:BGS|SGC|CGC|CSG|raw|ungraded|OC|MC|MK|ST|PD|OF)\b|PSA\s*(?:/\s*DNA|DNA)|\b(?:auto|autograph)\s*(?:grade\s*)?10\b.*\bPSA\b', title, re.I)):
        return None
    if year is None and not topps:
        return None
    if topps and rookie_review.review_listing(row, rookie_reference)['status'] == 'rejected':
        return None
    pattern = r'\b((?:CDA|BCPA|B(?:C|D)?A|CPA|BCAP|BPA|BCA)[- ]*[A-Z0-9]+)\b'
    if topps:
        pattern = r'\b((?:RA|CRA|AC|CPA|CBA|SCCA|FA|ROA|PA|A)[-][A-Z0-9]+)\b'
    number = re.search(pattern, title.upper())
    if topps and number is None:
        number = re.search(r'#\s*((?:RA|CRA|AC|SCCA|FA|ROA|PA)[A-Z0-9]+)\b', title.upper())
    issue = re.sub(r'[^A-Z0-9]', '', number[1]) if number else None
    if not topps and reference:
        if issue is not None and issue != reference['issue']:
            return None
        issue = reference['issue']
    if topps:
        set_name = topps_set(title)
        # Recover a missing number only from one unambiguous matching historical issue.
        options = {r['issue'] for r in references if r.get('card_type') == 'topps-rookie'
                   and r['year'] == year and r.get('set_name') == set_name and r.get('parallel') == parallel and r.get('serial', 499) == serial}
        if issue is None and len(options) == 1:
            issue = next(iter(options))
        return dict(card_type='topps-rookie', set_name=set_name, parallel=parallel, serial=serial, year=year, grade=grade, issue=issue)
    return complete_identity({'year': year, 'grade': grade, 'issue': issue, 'parallel': parallel, 'serial': serial})


def positive(value):
    return isinstance(value, (int, float)) and math.isfinite(value) and value > 0


def percentile(prices, fraction):
    ordered = sorted(prices)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower), 2)


def evaluate(name, active, sold, now=None, rookie_reference=None, sale_days=0, last_sales=0, value_basis="database"):
    if sale_days not in (0, 30, 90) or last_sales not in (0, 5, 10, 15) or value_basis not in ("database", "psa"):
        raise ValueError("Invalid comparable-sale filters")
    now = now or datetime.now(UTC)
    groups = {}
    references = [{**complete_identity(r['verified_identity']), 'first_verified': r.get('first_card_verified', True)} for r in sold if r.get('verified_identity')]
    rejected = 0
    cutoff = now - timedelta(days=sale_days) if sale_days else None
    for source, rows in [('sold', sold)]:
        seen = set()
        for row in rows:
            ident = complete_identity(row['verified_identity']) if row.get('verified_identity') else identity(row, name, references, rookie_reference)
            if not ident or ident['year'] is None or ident['set_name'] is None or ident['parallel'] == 'unspecified' or ident['serial'] not in (250, 299, 499) or row.get('currency') != 'USD' or not row.get('item_id') or (row.get('dataset', 'database'), row.get('event_key', row['item_id'])) in seen:
                rejected += 1
                continue
            seen.add((row.get('dataset', 'database'), row.get('event_key', row['item_id'])))
            if not row.get('sold_at'):
                continue
            try:
                sale_date = datetime.fromisoformat(row['sold_at'].replace('Z', '+00:00'))
                if sale_date.tzinfo is None or sale_date > now or (cutoff and sale_date < cutoff):
                    continue
            except (ValueError, TypeError):
                continue
            price = row.get('sold_price')
            if not positive(price):
                continue
            if row.get('observation_kind') in ('live_bid', 'post_close_observation'):
                continue
            dataset = row.get('dataset', 'database')
            if dataset not in ('database', 'psa'):
                continue
            key = (dataset, *(ident[k] for k in IDENTITY_FIELDS))
            groups.setdefault(key, {}).setdefault(source, []).append({**row, 'comp_price': price})
    values = []
    for key, sources in groups.items():
        source = 'sold'
        comps = sorted(sources[source], key=lambda r: r['sold_at'], reverse=True)
        if last_sales:
            comps = comps[:last_sales]
        values.append(dict(zip(IDENTITY_FIELDS, key[1:])) | dict(source=source, dataset=key[0],
                           fair_value=round(median(r['comp_price'] for r in comps), 2), count=len(comps),
                           price_p25=percentile([r['comp_price'] for r in comps], .25),
                           price_p75=percentile([r['comp_price'] for r in comps], .75),
                           comps=comps, latest_sale=comps[0]['sold_at'], oldest_sale=comps[-1]['sold_at'], as_of=now.isoformat()))
    rows = []
    for row in {r['item_id']: r for r in active if r.get('item_id')}.values():
        if row.get('format') != 'auction':
            continue
        ident = identity(row, name, references, rookie_reference)
        if not ident:
            continue
        estimates = {dataset: next((v for v in values if v['dataset'] == dataset and all(v[k] == ident[k] for k in ident)), None) for dataset in ('database', 'psa')}
        value = estimates[value_basis]
        shipping = row.get('shipping')
        known_shipping = isinstance(shipping, (float, int)) and math.isfinite(shipping) and shipping >= 0
        comparison = round(row['price'] + (shipping if known_shipping else 0), 2) if row.get('currency') == 'USD' and positive(row.get('price')) else None
        total = comparison if known_shipping else None
        fair = value['fair_value'] if value else None
        discount = round((1 - comparison / fair) * 100, 2) if comparison is not None and fair else None
        review = rookie_review.review_listing(row, rookie_reference) if ident['card_type'] == 'topps-rookie' else None
        rows.append({**row, **ident, 'card_review': review, 'delivered_price': total, 'fair_value': fair,
                     'estimates': {k: {field: v[field] for field in ('fair_value', 'price_p25', 'price_p75', 'count', 'latest_sale', 'oldest_sale')} if v else None for k, v in estimates.items()},
                     'value_basis': value_basis, 'comparison_price': comparison, 'shipping_included': known_shipping,
                     'price_p25': value['price_p25'] if value else None,
                     'price_p75': value['price_p75'] if value else None,
                     'discount_pct': discount, 'source': value['source'] if value else None,
                     'comp_count': value['count'] if value else 0,
                     'max_bid': round(max(0, fair - (shipping if known_shipping else 0) - .01), 2) if fair and comparison is not None else None,
                     'candidate': discount is not None and discount > 0})
    rows.sort(key=lambda r: (0 if r['grade'] == 10 else 1 if r['grade'] == 9 else 2, not r['candidate'], -(r['discount_pct'] or 0)))
    return dict(rows=rows, valuations=values, excluded_observations=rejected, sale_filters=dict(days=sale_days, last=last_sales, basis=value_basis))
