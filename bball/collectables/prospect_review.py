"""Check 1st Bowman/autograph title wording and the player's expected card year.

Refractor selection belongs to the eBay query. Do not add requirements
for card numbers, authentication, set families or seller item specifics here.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def year_references() -> dict:
    return json.loads(Path(__file__).with_name('first_bowman_years.json').read_text())


def year_reference(prospect_id: str, name: str) -> dict | None:
    reference = year_references().get(str(prospect_id))
    # IDs, not names alone, prevent matching another player with the same name.
    return reference if reference and normalize(reference['name']) == normalize(name) else None


def normalize(value: str) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', unicodedata.normalize('NFKD', str(value or ''))
                  .encode('ascii', 'ignore').decode().lower()).strip()


def first_mark(text: str) -> bool:
    words = set(normalize(text).split())
    return 'bowman' in words and bool(words & {'1st', 'first'})


def in_person(text: str) -> bool:
    return bool(re.search(r'\bin person\b', normalize(text)))


def autograph_mark(text: str) -> bool:
    text = normalize(text)
    word = r'(?:autos?|autographs?|autographed)'
    return bool(re.search(r'\b' + word + r'\b', text)) and not bool(re.search(
        r'\b(?:no|non|not|without)(?: an?)? ' + word + r'\b|\bnonauto\b', text))


def candidate(title: str, name: str) -> bool:
    words = set(normalize(title).split())
    return (all(word in words for word in normalize(name).split()) and first_mark(title)
            and autograph_mark(title) and not in_person(title))


def title_year(title: str) -> int | None:
    # Don't read serial numbers (/2025, 2024/2025) or certificate IDs as years.
    years = {int(m[1]) for m in re.finditer(r'(?<![\d/])((?:19|20)\d{2})(?![\d/])', title)}
    return next(iter(years)) if len(years) == 1 else None


def listing_year(item: dict) -> int | None:
    year = title_year(item.get('title', ''))
    if year is not None:
        return year
    specifics = {normalize(k): str(v) for k, v in item.get('specifics', {}).items()}
    for key in ('season', 'year manufactured', 'set'):
        year = title_year(specifics.get(key, ''))
        if year is not None:
            return year
    return None


def review_listing(item: dict, name: str, reference: dict | None = None) -> dict:
    expected = reference.get('year') if reference else None
    actual = listing_year(item)
    reasons = []
    evidence = []
    if in_person(item.get('title', '') + ' ' + item.get('description', '')):
        reasons.append('Listing says in person')
    if not candidate(item.get('title', ''), name):
        reasons.append('Title must identify the player, 1st Bowman, and auto or autograph')
    else:
        evidence.append('Title contains 1st/first, Bowman, and auto/autograph in any order (case-insensitive)')
    if expected is not None and actual is not None and actual != expected:
        reasons.append(f'Card year {actual} does not match expected 1st Bowman year {expected}')
    elif expected is not None and actual == expected:
        evidence.append(f'Card year {actual} matches expected 1st Bowman year')
    else:
        evidence.append('Year unverified: listing year missing' if actual is None
                        else 'Year unverified: expected year not yet sourced')
    return {'status': 'rejected' if reasons else 'passed', 'reasons': reasons,
            'evidence': evidence, 'sources': reference.get('sources', []) if reference else [],
            'expected_year': expected, 'listing_year': actual,
            'year_verified': expected is not None and expected == actual,
            'method': 'Case-insensitive, unordered 1st/first + Bowman + auto/autograph tokens and year check'}
