"""Title-matched Cosmic Chrome rookie refractors, priced by serial denominator."""
import math
import re
from statistics import median

from . import cards
from .prospect_review import normalize

SELECTION_VERSION = 'cosmic-serial-v1'
QUERY_KEY = 'cosmic-war100'
DEFAULT_SERIALS = (299, 99, 75, 50)


def serial_number(title: str) -> int | None:
    values = set()
    for match in re.finditer(r'(?<!\d{4})/\s*(\d{1,4})\b|\b(?:out\s+of|numbered\s+to)\s+(\d{1,4})\b', title, re.I):
        values.add(int(match[1] or match[2]))
    return next(iter(values)) if len(values) == 1 and next(iter(values)) > 0 else None


def matches(title: str, name: str) -> bool:
    normalized = normalize(title)
    words = set(normalized.split())
    return (bool(normalize(name)) and set(normalize(name).split()) <= words
            and {'cosmic', 'chrome'} <= words and bool(words & {'rc', 'rookie'})
            and bool(words & {'refractor', 'refractors'})
            and not re.search(r'\b(?:non|not|no)\s*(?:rc|rookie|refractor)\b|\brookie\s+cup\b', normalized)
            and not cards.parse_title(title)['lot'])


def summarize(rows: list[dict], as_of: str, possibly_truncated: bool = False) -> dict:
    unique = {r['item_id']: r for r in rows if r.get('item_id') and serial_number(r.get('title', ''))}
    priced = [r for r in unique.values() if r.get('currency') == 'USD'
              and isinstance(r.get('price'), (int, float)) and math.isfinite(r['price']) and r['price'] > 0]
    serials = sorted(set(DEFAULT_SERIALS) | {serial_number(r['title']) for r in unique.values()}, reverse=True)
    groups = {}
    for serial in serials:
        group = [r for r in priced if serial_number(r['title']) == serial]
        groups[str(serial)] = dict(median=round(median(r['price'] for r in group), 2) if group else None,
                                  count=len(group), auction_count=sum(r.get('format') == 'auction' for r in group),
                                  unverified_year_count=len(group))
    return dict(selection_version=SELECTION_VERSION, query_key=QUERY_KEY, serials=groups,
                count=len(priced), matched_count=len(unique), excluded_grade_count=0, as_of=as_of,
                currency='USD', source='active_listings', possibly_truncated=possibly_truncated,
                basis='USD asking prices and current bids by serial denominator, all card grades combined; shipping and tax excluded')
