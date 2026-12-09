"""Trading card helpers: read card attributes from listing titles and value listings against comps."""
import re

import pandas as pd

GRADER_NAMES = {
    'PSA': 'Professional Sports Authenticator (PSA)',
    'BGS': 'Beckett Grading Services (BGS)',
    'SGC': 'Sportscard Guaranty Corporation (SGC)',
    'CGC': 'Certified Guaranty Company (CGC)',
    'CSG': 'Certified Sports Guaranty (CSG)',
    'HGA': 'Hybrid Grading Approach (HGA)',
    'TAG': 'Technical Authentication & Grading (TAG)',
    'BVG': 'Beckett Vintage Grading (BVG)',
}
_GRADERS = '|'.join(GRADER_NAMES)
_GRADE = re.compile(
    rf'\b({_GRADERS})\s*(?:GEM\s*(?:MINT|MT)|PRISTINE|BLACK\s*LABEL|MINT|MT|NM-MT|NM|EX-MT|EX)?\s*(10|[1-9](?:\.5)?)\b',
    re.IGNORECASE,
)
_ROOKIE = re.compile(r'\b(RC|ROOKIE|1ST BOWMAN)\b', re.IGNORECASE)
_AUTO = re.compile(r'\b(AUTO|AUTOS|AUTOGRAPH|AUTOGRAPHED|SIGNED)\b', re.IGNORECASE)
_SERIAL = re.compile(r'(?<!\d{4})/\s*(\d{1,4})\b')  # "/99", "#/25", "12/50"; not "2018/19"
_LOT = re.compile(r'\b(LOT|LOTS|\d+\s*CARDS?|BUNDLE|COLLECTION)\b', re.IGNORECASE)


def to_grade(text: str | float | None) -> float | None:
    """'9.5' / 'Gem Mint 10' / 10 → 9.5 / 10.0; None when there is no 1–10 grade."""
    m = re.search(r'\b(10|[1-9](?:\.5)?)\b', str(text or ''))
    return float(m.group(1)) if m else None


def grader_code(text: str | None) -> str | None:
    """'Professional Sports Authenticator (PSA)' / 'psa' → 'PSA'."""
    m = re.search(rf'\b({_GRADERS})\b', str(text or ''), re.IGNORECASE)
    return m.group(1).upper() if m else None


def parse_title(title: str) -> dict:
    """Card attributes from a listing title: grader, grade, rookie, auto, serial (print run), lot."""
    grade = _GRADE.search(title)
    serial = _SERIAL.search(title)
    return {
        'grader': grade.group(1).upper() if grade else None,
        'grade': float(grade.group(2)) if grade else None,
        'rookie': bool(_ROOKIE.search(title)),
        'auto': bool(_AUTO.search(title)),
        'serial': int(serial.group(1)) if serial else None,
        'lot': bool(_LOT.search(title)),
    }


def grade_bucket(df: pd.DataFrame) -> pd.Series:
    """Comparable-grade key per row: 'PSA 10', 'BGS 9.5', or 'raw' for ungraded cards."""
    graded = df['grader'].notna() & df['grade'].notna()
    label = df['grader'].fillna('') + ' ' + df['grade'].map(lambda g: f'{g:g}' if pd.notna(g) else '')
    return label.where(graded, 'raw')


def market_values(comps: pd.DataFrame, min_comps: int = 3) -> pd.DataFrame:
    """Median ``comp_price`` per grade bucket (buckets with fewer than ``min_comps`` dropped)."""
    if comps.empty:
        return pd.DataFrame(columns=['market_value', 'n_comps']).rename_axis('bucket')
    stats = (comps.assign(bucket=grade_bucket(comps)).groupby('bucket')['comp_price']
             .agg(market_value='median', n_comps='count'))
    return stats[stats['n_comps'] >= min_comps]


def score_listings(listings: pd.DataFrame, comps: pd.DataFrame, min_comps: int = 3) -> pd.DataFrame:
    """Add ``bucket``, ``market_value``, ``n_comps`` and ``discount`` (1 - total / market value).

    Listings are compared only with comps of the same grade bucket; a listing whose bucket has
    too few comps gets no market value.
    """
    if listings.empty:
        return listings.assign(bucket=None, market_value=None, n_comps=None, discount=None)
    scored = listings.assign(bucket=grade_bucket(listings)).join(market_values(comps, min_comps), on='bucket')
    scored['discount'] = (1 - scored['total'] / scored['market_value']).round(3)
    return scored


def good_listings(scored: pd.DataFrame, min_discount: float = 0.2, min_feedback_pct: float = 98.0,
                  min_feedback_score: int = 50) -> pd.DataFrame:
    """Scored listings at least ``min_discount`` under market from sellers with solid feedback,
    excluding lots; biggest discount first."""
    if scored.empty:
        return scored
    keep = (
        (scored['discount'] >= min_discount)
        & ~scored['lot']
        & (scored['seller_feedback_pct'].fillna(0) >= min_feedback_pct)
        & (scored['seller_feedback_score'].fillna(0) >= min_feedback_score)
    )
    return scored[keep].sort_values('discount', ascending=False, ignore_index=True)
