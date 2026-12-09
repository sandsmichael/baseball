from itertools import permutations

import pytest

from bball.collectables.prospect_review import (
    candidate, first_mark, review_listing, listing_year, title_year, year_reference, year_references,
)


@pytest.mark.parametrize('title', [
    '2024 Jane Doe 1st Bowman Refractor Auto',
    '2024 Jane Doe Bowman 1st Refractor Auto',
    'Jane Doe FIRST BOWMAN Chrome Auto',
    'Jane Doe Bowman Chrome Draft 1st Auto',
    'Jane Doe 1st-Bowman Auto',
    'Jane Doe 1st Bowman Auto 1st Round Pick',
])
def test_first_refers_to_bowman(title):
    assert candidate(title, 'Jane Doe')


@pytest.mark.parametrize('title', [
    'Jane Doe Bowman Auto 1st Round Pick',
    'Jane Doe Bowman Refractor 1st Edition Auto',
    'Jane Doe 1st Edition Bowman Auto',
    'Jane Doe Bowman 1st round pick Auto',
    'Jane Doe Bowman 1st Edition Auto',
    'Jane Doe Not a 1st Bowman Auto',
    'Jane Doe Bowman Auto 1st print',
    'Jane Doe Bowman Refractor Auto 1st',
])
def test_first_and_bowman_do_not_need_to_be_adjacent(title):
    assert first_mark(title)


@pytest.mark.parametrize('extra', ['IP Auto', 'Redemption', 'PSA Authenticated',
                                  'BDC-22', 'Sapphire', 'lot of 2', 'Sterling'])
def test_no_extra_restrictions(extra):
    result = review_listing({
        'title': f'2024 Jane Doe 1st Bowman Refractor Auto {extra}',
        'specifics': {'Autographed': 'No', 'Manufacturer': 'Other', 'Set': 'Other',
                      'Card Number': 'BDC-22', 'Features': 'Rookie'},
    }, 'Jane Doe', {'year': 2024, 'sources': []})
    assert result['status'] == 'passed'
    assert result['year_verified']


def test_wrong_year_rejected():
    result = review_listing({'title': '2025 Jane Doe 1st Bowman Auto Refractor'},
                            'Jane Doe', {'year': 2024, 'sources': []})
    assert result['status'] == 'rejected'
    assert result['listing_year'] == 2025


def test_missing_year_or_reference_does_not_hide_cards():
    for item, reference in [({'title': 'Jane Doe 1st Bowman Auto'}, {'year': 2024}),
                            ({'title': '2024 Jane Doe Bowman 1st Auto'}, None)]:
        result = review_listing(item, 'Jane Doe', reference)
        assert result['status'] == 'passed'
        assert not result['year_verified']


def test_listing_year_fallback_and_serial_numbers():
    assert title_year('2024 Bowman Auto /2025 1232025000') == 2024
    assert title_year('Bowman Auto 2024/2025') is None
    assert title_year('2024 Bowman graded in 2025') is None
    assert listing_year({'title': 'Bowman 1st', 'specifics': {'Season': '2024'}}) == 2024
    assert listing_year({'title': '2024 Bowman 1st', 'specifics': {'Season': '2025'}}) == 2024


def test_reference_identity_and_first_card_not_first_auto():
    refs = year_references()
    by_name = {r['name']: (key, r) for key, r in refs.items()}
    for name, year in [('Konnor Griffin', 2024), ('Jesús Made', 2025),
                       ('Sebastian Walcott', 2023), ('Connelly Early', 2023),
                       ('Zyhir Hope', 2024), ('Luis Peña', 2025)]:
        key, reference = by_name[name]
        assert reference['year'] == year
        assert year_reference(key, name) == reference
        assert reference['sources']
    assert year_reference('unrelated-id', 'Luis Peña') is None
    assert year_reference(by_name['Luis Peña'][0], 'Other Player') is None


@pytest.mark.parametrize('phrase', ['in person', 'IN PERSON', 'in-person'])
def test_exclude_in_person(phrase):
    title = f'2024 Jane Doe 1st Bowman refractor auto {phrase}'
    assert not candidate(title, 'Jane Doe')
    assert review_listing({'title': title}, 'Jane Doe')['status'] == 'rejected'
    assert review_listing({'title': '2024 Jane Doe 1st Bowman auto',
                           'description': f'Signed {phrase}.'}, 'Jane Doe')['status'] == 'rejected'


@pytest.mark.parametrize('word', ['Auto', 'AUTO', 'Autograph', 'Autographed', 'Autographs'])
def test_autograph_title_required_and_variants_supported(word):
    assert candidate(f'Jane Doe 1st Bowman Refractor {word} /499', 'Jane Doe')


@pytest.mark.parametrize('suffix', ['', 'Non-Auto', 'No Autograph', 'Without Auto', 'Not an Autograph', 'Nonauto', 'Automatic'])
def test_non_autograph_titles_rejected(suffix):
    title = f'Jane Doe 1st Bowman Refractor /499 {suffix}'
    assert not candidate(title, 'Jane Doe')
    assert review_listing({'title': title}, 'Jane Doe')['status'] == 'rejected'


@pytest.mark.parametrize('words', list(permutations(['1sT', 'bOwMaN', 'AuToGrApHeD'])))
def test_all_word_orders_and_case_keep_year_check(words):
    title = '2024 Jane Doe ' + ' Chrome /499 '.join(words)
    assert candidate(title, 'Jane Doe')
    assert review_listing({'title': title}, 'Jane Doe', {'year': 2024})['status'] == 'passed'
    assert review_listing({'title': title}, 'Jane Doe', {'year': 2025})['status'] == 'rejected'


@pytest.mark.parametrize('word', ['Auto', 'Autos', 'Autograph', 'Autographs', 'Autographed'])
def test_autograph_variants_before_other_words(word):
    assert candidate(f'2024 Jane Doe {word} Chrome Bowman Refractor 1st', 'Jane Doe')


@pytest.mark.parametrize('title', ['Jane Doe 1st Auto', 'Jane Doe Bowman Auto',
                                  'Jane Doe Bowman 1st', 'Jane Doe 1st Bowmanship Auto',
                                  'Jane Doe Bowman 21st Auto', 'Jane Doe 1st Bowman Automatic'])
def test_all_three_whole_words_required(title):
    assert not candidate(title, 'Jane Doe')
