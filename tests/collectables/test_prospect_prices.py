from concurrent.futures import ThreadPoolExecutor

import pytest

from bball.collectables import prospect_prices
from bball.storage import DataStore


@pytest.mark.parametrize('text', ['refractor 123/499', 'refractor / 499', 'numbered to 499', 'out of 499'])
def test_499_match(text):
    assert prospect_prices.is_499(text)


@pytest.mark.parametrize('text', ['/1499', '/4999', '/99', 'price $499', 'card #499'])
def test_other_numbers_are_not_499(text):
    assert not prospect_prices.is_499(text)


def test_median_all_formats_dedupes_and_excludes_invalid_prices():
    def row(id, price, **extra):
        return dict(item_id=id, title='1st Bowman Auto Refractor /499', price=price,
                    currency='USD', format='fixed', shipping=10, review={'year_verified': True}, **extra)
    rows = [row('a', 100), row('a', 100), row('b', 200), row('c', 900)]
    rows[2]['format'] = 'auction'
    rows[3]['title'] += ' PSA 10'  # PSA 10 must have its own median.
    rows += [row('bad', float('nan')), row('missing', None), row('zero', 0), row('negative', -1)]
    rows += [{**row('foreign', 10), 'currency': 'EUR'}, {**row('other', 1), 'title': '/99'}]
    snapshot = prospect_prices.summarize(rows, '2026-11-09T10:00:00+00:00', True)
    assert snapshot['raw']['median'] == 150
    assert snapshot['psa10']['median'] == 900
    assert snapshot['raw']['count'] == 2
    assert snapshot['psa10']['count'] == 1
    assert snapshot['count'] == 3
    assert snapshot['raw']['auction_count'] == 1
    assert snapshot['possibly_truncated']
    assert snapshot['source'] == 'active_listings'
    assert snapshot['raw']['unverified_year_count'] == 0
    assert prospect_prices.summarize(rows[:3], snapshot['as_of'])['raw']['median'] == 150
    assert prospect_prices.summarize([], snapshot['as_of'])['raw']['median'] is None


def test_durable_concurrent_writes_and_newer_snapshot_wins(tmp_path):
    store = DataStore(tmp_path)
    snapshot = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda id: prospect_prices.save(store, id, 2026, snapshot), ['a', 'b', 'c']))
    assert len(prospect_prices.read_all(DataStore(tmp_path), 2026)) == 3
    assert prospect_prices.read_all(store, 2025) == {}
    older = {**snapshot, 'as_of': '2026-11-08T10:00:00+00:00', 'raw': {**snapshot['raw'], 'median': 50}}
    prospect_prices.save(store, 'a', 2026, older)
    assert prospect_prices.read_all(store, 2026)['a'] == snapshot


def test_history_preserves_observations_across_seasons_and_restarts(tmp_path):
    store = DataStore(tmp_path)
    newer = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    older = {**newer, 'as_of': '2026-11-08T10:00:00+00:00', 'raw': {**newer['raw'], 'median': 50, 'count': 2}}
    prospect_prices.save(store, 'a', 2026, newer)
    prospect_prices.save(store, 'a', 2026, older)
    prospect_prices.save(store, 'a', 2026, older)
    prospect_prices.save(store, 'a', 2027, {**newer, 'as_of': '2027-01-01T10:00:00+00:00'})
    prospect_prices.save(store, 'b', 2026, older)
    history = prospect_prices.read_history(DataStore(tmp_path), 'a')
    assert [r['raw']['median'] for r in history] == [50, None, None]
    assert [r['season'] for r in history] == [2026, 2026, 2027]
    assert prospect_prices.read_all(store, 2026)['a'] == newer
    assert prospect_prices.read_history(store, 'missing') == []


def test_history_migrates_existing_latest_snapshot(tmp_path):
    import json
    import sqlite3
    store = DataStore(tmp_path)
    path = store.path('collectables', 'prospect_prices', 'medians').with_suffix('.sqlite3')
    path.parent.mkdir(parents=True)
    snapshot = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE medians (prospect_id TEXT, season INTEGER, as_of TEXT, snapshot TEXT, PRIMARY KEY (prospect_id, season))')
        db.execute('INSERT INTO medians VALUES (?, ?, ?, ?)', ('a', 2026, snapshot['as_of'], json.dumps(snapshot)))
    assert prospect_prices.read_history(store, 'a') == [{**snapshot, 'season': 2026}]
    assert prospect_prices.read_history(store, 'a') == [{**snapshot, 'season': 2026}]


def test_median_excludes_cards_without_autograph_title():
    rows = [dict(item_id=str(i), title=f'1st Bowman Refractor /499 {word}',
                 price=price, currency='USD', format='fixed')
            for i, (word, price) in enumerate([('Auto', 100), ('Autograph', 200),
                                               ('', 1), ('Non-Auto', 2), ('No Autograph', 3)])]
    snapshot = prospect_prices.summarize(rows, '2026-11-09T10:00:00+00:00')
    assert snapshot['raw']['median'] == 150
    assert snapshot['count'] == snapshot['matched_count'] == 2
    assert snapshot['selection_version'] == prospect_prices.SELECTION_VERSION


def test_legacy_medians_are_archived_not_displayed_as_autograph_only(store):
    snapshot = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    snapshot.pop('selection_version')
    prospect_prices.save(store, 'a', 2026, snapshot)
    assert prospect_prices.read_all(store, 2026) == {}
    assert len(prospect_prices.read_history(store, 'a')) == 1


@pytest.mark.parametrize('title,condition,expected', [
    ('Auto /499', None, 'raw'),
    ('Auto /499 RAW', 'Ungraded', 'raw'),
    ('Auto /499 PSA 10', 'Graded', 'psa10'),
    ('Auto /499 PSA GEM MINT 10', None, 'psa10'),
    ('Auto /499 PSA 10 AUTO 10', None, 'psa10'),
    ('Auto /499 PSA 9 AUTO 10', None, 'psa9'),
    ('Auto /499 PSA 9', 'Graded', 'psa9'),
    ('Auto /499 psa9', None, 'psa9'),
    ('Auto /499 PSA10', None, 'psa10'),
    ('Auto /499 PSA 9.5', None, None),
    ('Auto /499 PSA8', None, None),
    ('Auto /499 RAW psaReady', None, None),
    ('Auto /499 RAW xPsAx', 'Ungraded', None),
    ('Auto /499 PSA AUTO 10', None, None),
    ('Auto /499 PSA/DNA 10', None, None),
    ('Auto /499 BGS 10', None, None),
    ('Auto /499 SGC 10', None, None),
    ('Auto /499 PSA Authentic', None, None),
    ('Auto /499 slab', None, None),
    ('Auto /499', 'Graded', None),
    ('Auto /499 PSA 10', 'Ungraded', None),
    ('Auto /499 RAW PSA 10?', None, None),
])
def test_grade_bucket(title, condition, expected):
    assert prospect_prices.grade_bucket({'title': title, 'condition': condition}) == expected


def test_other_and_unknown_grades_do_not_pollute_either_median():
    rows = [dict(item_id=str(i), title=f'1st Bowman Auto Refractor /499 {grade}', price=price, currency='USD')
            for i, (grade, price) in enumerate([('RAW', 100), ('PSA 10', 500), ('PSA 9', 200),
                                               ('BGS 10', 1000), ('PSA AUTO 10', 9999), ('slab', 1)])]
    result = prospect_prices.summarize(rows, '2026-11-09T12:00:00+00:00')
    assert result['raw']['median'] == 100
    assert result['psa10']['median'] == 500
    assert result['raw']['count'] == result['psa10']['count'] == 1
    assert result['psa9']['median'] == 200
    assert result['psa9']['count'] == 1
    assert result['count'] == 3
    assert result['excluded_grade_count'] == 3
    assert 'median' not in result
    empty = prospect_prices.summarize([], result['as_of'])
    assert empty['raw']['median'] is None and empty['psa10']['median'] is None and empty['psa9']['median'] is None


def test_grade_conflict_is_excluded():
    assert prospect_prices.grade_bucket({'title': 'PSA 9 Auto /499', 'grader': 'PSA', 'grade': 10}) is None


def test_previous_grade_filter_snapshots_are_archived(store):
    snapshot = prospect_prices.summarize([], '2026-11-09T10:00:00+00:00')
    snapshot['selection_version'] = 'auto-grade-v2'
    prospect_prices.save(store, 'a', 2026, snapshot)
    assert prospect_prices.read_all(store, 2026) == {}
    assert len(prospect_prices.read_history(store, 'a')) == 1


def test_psa_substrings_cannot_contaminate_saved_raw_median(store):
    rows = [
        dict(item_id=str(i), title=f'1st Bowman Auto /499 {title}', price=price, currency='USD')
        for i, (title, price) in enumerate([
            ('raw', 100), ('PSA8', 900), ('psaAuthentic', 800),
            ('PSA10', 500), ('PSA9', 200),
        ])
    ]
    snapshot = prospect_prices.summarize(rows, '2026-11-09T10:00:00+00:00')
    prospect_prices.save(store, 'a', 2026, snapshot)
    saved = prospect_prices.read_all(store, 2026)['a']
    assert saved['raw']['median'] == 100
    assert saved['raw']['count'] == 1
    assert saved['psa9']['median'] == 200
    assert saved['psa10']['median'] == 500
    assert saved['excluded_grade_count'] == 2
