"""Deterministic checks against saved card-search criteria, without changing its scope."""
import re
from . import cosmic_prices, prospect_review, prospect_prices


def query_matches(query: str, title: str) -> bool:
    words = set(prospect_review.normalize(title).split())
    contains = lambda text: bool(prospect_review.normalize(text)) and set(prospect_review.normalize(text).split()) <= words
    # Preserve eBay's common comma-separated OR groups and negative terms.
    groups = re.findall(r'\(([^()]+)\)', query)
    if any(not any(contains(term) for term in group.split(',')) for group in groups):
        return False
    remainder = re.sub(r'\([^()]+\)', '', query)
    negatives = re.findall(r'(?:^|\s)-("[^"]+"|\S+)', remainder)
    if any(contains(term) for term in negatives):
        return False
    remainder = re.sub(r'(?:^|\s)-("[^"]+"|\S+)', ' ', remainder)
    return not prospect_review.normalize(remainder) or set(prospect_review.normalize(remainder).split()) <= words


def review_listing(row: dict, query: str, condition_matches: bool):
    title = row.get('title', '')
    expected = prospect_review.title_year(query)
    actual = prospect_review.listing_year(row)
    serial = cosmic_prices.serial_number(title)
    expected_serial = cosmic_prices.serial_number(query)
    checks = [dict(label='Saved query match', passed=query_matches(query, title), detail=query),
              dict(label='Saved condition', passed=condition_matches)]
    if expected:
        checks.append(dict(label='Requested year', passed=actual == expected, detail=f'Expected {expected}; listing {actual or "unknown"}'))
    if expected_serial:
        checks.append(dict(label=f'Serial /{expected_serial}', passed=serial == expected_serial))
    return dict(serial=serial, is_499=prospect_prices.is_499(title), price_grade=prospect_prices.grade_bucket(row),
                review=dict(checks=checks, sources=[], evidence=['Compared with saved query and condition'],
                            year_verified=expected is not None and expected == actual, expected_year=expected,
                            listing_year=actual, method='Saved query tokens, OR groups, exclusions, year, serial and condition'))
