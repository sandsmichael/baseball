"""Sourced rookie-card years; never infer a card year from an MLB debut."""
import json
from functools import lru_cache
from pathlib import Path
from . import prospect_review


@lru_cache(maxsize=1)
def year_references():
    return json.loads(Path(__file__).with_name('topps_rookie_years.json').read_text())


def year_reference(player_id: str, name: str):
    reference = year_references().get(str(player_id))
    return reference if reference and prospect_review.normalize(reference['name']) == prospect_review.normalize(name) else None


def review_listing(item: dict, reference: dict | None):
    expected = reference.get('year') if reference else None
    actual = prospect_review.listing_year(item)
    year_match = expected is not None and expected == actual
    plus_one = expected is not None and actual == expected + 1
    logo = item.get('rc_logo_review') or {}
    logo_verified = (logo.get('confirmed') is True and bool(item.get('image_url'))
                     and logo.get('image_url') == item.get('image_url')
                     and logo.get('item_id') == item.get('item_id'))
    eligible = year_match or logo_verified
    return dict(status='passed', reasons=[],
                evidence=[f'Sourced rookie-card year: {expected}' if expected else 'Rookie-card year not yet sourced']
                         + (['RC logo confirmed by user on listing image'] if logo_verified else []),
                expected_year=expected, listing_year=actual, year_verified=year_match,
                rookie_eligible=eligible, rc_logo_verified=logo_verified,
                year_plus_one=plus_one, year_warning=plus_one and not eligible,
                sources=reference.get('sources', []) if reference else [],
                method='Matching sourced rookie-card year OR confirmed RC logo; year +1 is a warning, other unverified years are red')
