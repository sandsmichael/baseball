import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import pytest

from bball.data import SEASONAL, BaseballData, _merge_boards, _runs, normalize_name, parse_seasons


@pytest.mark.parametrize('arg, expected', [
    (2024, [2024]),
    ('2024', [2024]),
    ('2020-2023', [2020, 2021, 2022, 2023]),
    (' 2023 - 2021 ', [2021, 2022, 2023]),
    ([2024, 2022, 2024], [2022, 2024]),
    (range(2019, 2021), [2019, 2020]),
    (None, [2030]),
])
def test_parse_seasons(arg, expected):
    assert parse_seasons(arg, default=2030) == expected


def test_parse_seasons_rejects_garbage():
    with pytest.raises(ValueError):
        parse_seasons('last year')


def test_normalize_name():
    assert normalize_name('José Ramírez') == 'jose ramirez'
    assert normalize_name("Travis d'Arnaud") == 'travis darnaud'


def test_runs_splits_consecutive_days():
    d = [datetime(2024, 4, n).date() for n in (1, 2, 3, 4, 6, 7)]
    assert [len(r) for r in _runs(d, max_len=3)] == [3, 1, 2]


def test_merge_boards():
    a = pd.DataFrame({'mlbam_id': pd.array([1, 2], 'Int64'), 'Name': ['A', 'B'], 'Season': 2024, 'pa': [10, 20]})
    b = pd.DataFrame({'mlbam_id': pd.array([2, 3, None], 'Int64'), 'Name': ['B', 'C', 'X'], 'Season': 2024,
                      'pa': [1, 2, 3], 'speed': [27.0, 29.0, 30.0]})
    m = _merge_boards({'empty': pd.DataFrame(), 'a': a, 'b': b}).set_index('mlbam_id')
    assert list(m.index) == [1, 2, 3]
    assert m.loc[3, 'Name'] == 'C'
    assert m.loc[2, 'pa_b'] == 1 and m.loc[2, 'pa'] == 20


def _fake(data, monkeypatch, name='batting'):
    calls = []

    def fetch(season):
        calls.append(season)
        return pd.DataFrame({'IDfg': [1], 'Season': [season]})
    monkeypatch.setitem(SEASONAL, name, SEASONAL[name].__class__('fangraphs', name, fetch, 1871))
    return calls


def test_reads_through_store(data, monkeypatch):
    calls = _fake(data, monkeypatch)
    df = data.batting('2020-2021')
    assert list(df['Season']) == [2020, 2021] and calls == [2020, 2021]
    data.batting(2021)
    assert calls == [2020, 2021]  # served from store
    data.batting(2021, refresh=True)
    assert calls == [2020, 2021, 2021]


def test_current_season_goes_stale(store, monkeypatch):
    # Keep the season before its final-cache cutoff regardless of the calendar.
    season = datetime.now().year + 1
    data = BaseballData(store=store, current_season=season, stale_after=timedelta(hours=12))
    calls = _fake(data, monkeypatch)
    data.batting(season)
    data.batting(season)
    assert calls == [season]
    old = (datetime.now() - timedelta(hours=13)).timestamp()
    os.utime(store.path('fangraphs', 'batting', season), (old, old))
    data.batting(season)
    assert calls == [season, season]


def test_completed_season_stored_midseason_is_refetched(store, monkeypatch):
    data = BaseballData(store=store, current_season=2026)
    calls = _fake(data, monkeypatch)
    data.batting(2025)
    midseason = datetime(2025, 7, 1).timestamp()
    os.utime(store.path('fangraphs', 'batting', 2025), (midseason, midseason))
    data.batting(2025)
    data.batting(2025)
    assert calls == [2025, 2025]  # refetched once, then final


def test_future_and_prehistoric_seasons_skipped(store, monkeypatch):
    data = BaseballData(store=store, current_season=2026)
    calls = _fake(data, monkeypatch)
    assert data.batting('1869-1871').shape[0] == 1
    assert data.batting(2027).empty
    assert calls == [1871]


def test_backfill_records_errors(data, monkeypatch):
    def boom(season):
        raise RuntimeError('nope')
    monkeypatch.setitem(SEASONAL, 'pitching', SEASONAL['pitching'].__class__('fangraphs', 'pitching', boom, 1871))
    _fake(data, monkeypatch, 'batting')
    result = data.backfill(2020, 2021, ['batting', 'pitching'], sleep=0)
    assert list(result['status'].str[:5]) == ['ok', 'ok', 'error', 'error']
    assert result['fetched'].tolist() == [True, True, False, False]


def test_backfill_rejects_unknown_dataset(data):
    with pytest.raises(KeyError):
        data.backfill(2020, 2020, ['nonsense'])


def test_stale_snapshot_returns_immediately_and_shares_refresh(data, monkeypatch):
    season = data.current_season
    old_frame = pd.DataFrame({'Season': [season], 'HR': [10]})
    data.store.save('fangraphs', 'batting', season, old_frame)
    old = datetime(season - 1, 7, 1).timestamp()
    os.utime(data.store.path('fangraphs', 'batting', season), (old, old))
    started, release = threading.Event(), threading.Event()
    calls = []

    def fetch(year):
        calls.append(year)
        started.set()
        assert release.wait(5)
        return pd.DataFrame({'Season': [year], 'HR': [20]})

    monkeypatch.setitem(SEASONAL, 'batting', SEASONAL['batting'].__class__('fangraphs', 'batting', fetch, 1871))
    try:
        frame, refreshing = data.season_snapshot('batting', season)
        assert refreshing and frame['HR'].tolist() == [10]
        assert started.wait(2)
        for _ in range(5):
            frame, refreshing = data.season_snapshot('batting', season)
            assert refreshing and frame['HR'].tolist() == [10]
        assert calls == [season]
        with data._cache_lock:
            pending = data._inflight[('fangraphs', 'batting', str(season))]
    finally:
        release.set()
    pending.result(timeout=5)
    frame, refreshing = data.season_snapshot('batting', season)
    assert not refreshing and frame['HR'].tolist() == [20]
    assert calls == [season]


def test_missing_season_waits_and_concurrent_readers_share_download(data, monkeypatch):
    started, release = threading.Event(), threading.Event()
    calls = []

    def fetch(year):
        calls.append(year)
        started.set()
        assert release.wait(5)
        return pd.DataFrame({'Season': [year]})

    monkeypatch.setitem(SEASONAL, 'batting', SEASONAL['batting'].__class__('fangraphs', 'batting', fetch, 1871))
    with ThreadPoolExecutor(max_workers=6) as pool:
        requests = [pool.submit(data.season_snapshot, 'batting', 2024) for _ in range(5)]
        requests.append(pool.submit(data.batting, 2024))
        try:
            assert started.wait(2)
            assert not any(request.done() for request in requests)
        finally:
            release.set()
        for request in requests[:-1]:
            frame, refreshing = request.result(timeout=5)
            assert not refreshing and frame['Season'].tolist() == [2024]
        assert requests[-1].result(timeout=5)['Season'].tolist() == [2024]
    assert calls == [2024]
    assert data.store.keys('fangraphs', 'batting') == ['2024']


def test_failed_background_refresh_keeps_stats_and_backs_off(data, monkeypatch):
    data.store.save('fangraphs', 'batting', 2024, pd.DataFrame({'HR': [10]}))
    old = datetime(2024, 7, 1).timestamp()
    os.utime(data.store.path('fangraphs', 'batting', 2024), (old, old))
    calls = []

    def fail(year):
        calls.append(year)
        raise RuntimeError('source unavailable')

    # Execute the background job immediately so the retry cooldown is deterministic.
    monkeypatch.setattr(threading.Thread, 'start', lambda thread: thread.run())
    monkeypatch.setitem(SEASONAL, 'batting', SEASONAL['batting'].__class__('fangraphs', 'batting', fail, 1871))
    frame, refreshing = data.season_snapshot('batting', 2024)
    assert refreshing and frame['HR'].tolist() == [10]
    frame, refreshing = data.season_snapshot('batting', 2024)
    assert not refreshing and frame['HR'].tolist() == [10]
    assert calls == [2024]


def test_missing_season_failure_is_retryable(data, monkeypatch):
    def fail(year):
        raise RuntimeError('source unavailable')

    monkeypatch.setitem(SEASONAL, 'batting', SEASONAL['batting'].__class__('fangraphs', 'batting', fail, 1871))
    with pytest.raises(RuntimeError, match='source unavailable'):
        data.season_snapshot('batting', 2024)
    calls = _fake(data, monkeypatch)
    frame, refreshing = data.season_snapshot('batting', 2024)
    assert not refreshing and frame['Season'].tolist() == [2024] and calls == [2024]
