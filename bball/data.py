"""BaseballData: the single entry point for stats, reading through the local DataStore.

Every method loads from ``data/`` when possible and fetches from the source on a miss.
Stored data is *final* once it was fetched after its subject was complete (a season after
Nov 15, a day of pitches two days later); anything not yet final is re-fetched once it is
older than ``stale_after`` (12h by default).
"""
import logging
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import partial

import pandas as pd

from bball import config
from bball.retrievers import bref, chadwick, fangraphs, mlb, pipeline, prospects, savant, statcast
from bball.storage import DataStore

log = logging.getLogger(__name__)

Seasons = int | str | Iterable[int] | None


def parse_seasons(seasons: Seasons, default: int = config.CURRENT_SEASON) -> list[int]:
    """Normalize ``2024``, ``"2020-2024"``, ``"2024"``, ``[2022, 2024]`` or ``None`` to a sorted list."""
    if seasons is None:
        return [default]
    if isinstance(seasons, int):
        return [seasons]
    if isinstance(seasons, str):
        m = re.fullmatch(r'\s*(\d{4})\s*(?:-\s*(\d{4})\s*)?', seasons)
        if not m:
            raise ValueError(f'cannot parse seasons {seasons!r}; use "2024" or "2020-2024"')
        start, end = int(m[1]), int(m[2] or m[1])
        return list(range(min(start, end), max(start, end) + 1))
    return sorted({int(s) for s in seasons})


def normalize_name(name: str) -> str:
    """Lowercase, accent-free, punctuation-free name for matching ('José Ramírez' -> 'jose ramirez')."""
    ascii_name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9 ]', '', ascii_name.lower()).strip()


@dataclass(frozen=True)
class Seasonal:
    """A dataset stored one file per season."""
    source: str
    dataset: str
    fetch: Callable[[int], pd.DataFrame]
    first: int


SEASONAL: dict[str, Seasonal] = {
    'batting': Seasonal('fangraphs', 'batting', partial(fangraphs.leaderboard, 'bat'), fangraphs.FIRST_SEASON),
    'pitching': Seasonal('fangraphs', 'pitching', partial(fangraphs.leaderboard, 'pit'), fangraphs.FIRST_SEASON),
    'team_batting': Seasonal('fangraphs', 'team_batting', partial(fangraphs.leaderboard, 'bat', teams=True),
                             fangraphs.FIRST_SEASON),
    'team_pitching': Seasonal('fangraphs', 'team_pitching', partial(fangraphs.leaderboard, 'pit', teams=True),
                              fangraphs.FIRST_SEASON),
    'bref_batting': Seasonal('bref', 'batting', bref.batting, bref.FIRST_SEASON),
    'bref_pitching': Seasonal('bref', 'pitching', bref.pitching, bref.FIRST_SEASON),
    'teams': Seasonal('mlb', 'teams', mlb.teams, mlb.FIRST_SEASON),
    'standings': Seasonal('mlb', 'standings', mlb.standings, mlb.FIRST_SEASON),
    'schedule': Seasonal('mlb', 'schedule', mlb.schedule, mlb.FIRST_SEASON),
    'rosters': Seasonal('mlb', 'rosters', mlb.rosters, mlb.FIRST_SEASON),
    **{name: Seasonal('savant', name, partial(savant.leaderboard, name), first)
       for name, (_, first) in savant.LEADERBOARDS.items()},
}

# Merged Savant views -> the leaderboards they combine (first board drives row order).
COMPOSITE: dict[str, tuple[str, ...]] = {
    'statcast_batting': ('batter_expected', 'batter_exitvelo', 'sprint_speed', 'bat_tracking'),
    'statcast_pitching': ('pitcher_expected', 'pitcher_exitvelo', 'pitcher_spin', 'pitcher_velo'),
    'fielding': ('outs_above_average', 'catcher_framing', 'catcher_poptime'),
}

DATASETS = (*SEASONAL, *COMPOSITE)


def _concat(frames: Iterable[pd.DataFrame | None]) -> pd.DataFrame:
    frames = [f for f in frames if f is not None and not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _merge_boards(boards: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Outer-join Savant leaderboards on (mlbam_id, Season), suffixing colliding columns with the board name."""
    merged = None
    for name, df in boards.items():
        if df.empty:
            continue
        df = df.dropna(subset=['mlbam_id'])
        if merged is None:
            merged = df
            continue
        merged = merged.merge(df.rename(columns={'Name': '_name'}), on=['mlbam_id', 'Season'],
                              how='outer', suffixes=('', f'_{name}'))
        merged['Name'] = merged['Name'].fillna(merged.pop('_name'))
    return merged.reset_index(drop=True) if merged is not None else pd.DataFrame()


class BaseballData:
    """Comprehensive, store-backed access to FanGraphs, Statcast, Baseball-Reference, MLB and Chadwick data.

    >>> data = BaseballData()
    >>> data.batting('2022-2024')            # FanGraphs player seasons
    >>> data.statcast_batting(2024)          # Savant leaderboards merged on mlbam_id
    >>> data.player('Shohei Ohtani')         # ids, bio, career rows
    """

    def __init__(self, store: DataStore | None = None, stale_after: timedelta = config.STALE_AFTER,
                 current_season: int = config.CURRENT_SEASON):
        self.store = store or DataStore()
        self.stale_after = stale_after
        self.current_season = current_season
        self.fetch_count = 0  # number of network fetches made by this instance
        self._cache_lock = threading.Lock()
        self._inflight: dict[tuple[str, str, str], Future] = {}
        self._retry_after: dict[tuple[str, str, str], float] = {}

    # ------------------------------------------------------------------ core caching

    def _cached(self, source: str, dataset: str, key: str | int, fetch: Callable[[], pd.DataFrame], *,
                final_after: datetime | None, max_age: timedelta | None = None,
                refresh: bool = False) -> pd.DataFrame:
        """Load ``source/dataset/key`` or fetch and store it.

        Stored data is used as-is when it was saved after ``final_after``; otherwise it
        is re-fetched once older than ``max_age`` (default ``stale_after``). If a refresh
        fails, the stale copy is returned with a warning.
        """
        return self._read_cached(source, dataset, key, fetch, final_after=final_after,
                                 max_age=max_age, refresh=refresh)[0]

    def season_snapshot(self, name: str, season: int) -> tuple[pd.DataFrame, bool]:
        """Selected season plus whether it needs polling; refresh stale copies in the background.

        A missing season waits for its first download. Concurrent readers share that
        download, including ordinary library reads and explicit refreshes.
        """
        spec = SEASONAL[name]
        return self._read_cached(spec.source, spec.dataset, season, partial(spec.fetch, season),
                                 final_after=datetime(season, 11, 15), background=True)

    def _read_cached(self, source, dataset, key, fetch, *, final_after, max_age=None,
                     refresh=False, background=False) -> tuple[pd.DataFrame, bool]:
        cache_key = (source, dataset, str(key))
        with self._cache_lock:
            stored = None if refresh else self.store.load(source, dataset, key)
            if stored is not None:
                updated = self.store.updated_at(source, dataset, key)
                final = final_after is not None and updated >= final_after
                if final or datetime.now() - updated < (max_age or self.stale_after):
                    return stored, False
            future = self._inflight.get(cache_key)
            if (background and stored is not None and future is None
                    and time.monotonic() < self._retry_after.get(cache_key, 0)):
                return stored, False
            owner = future is None
            if owner:
                future = Future()
                self._inflight[cache_key] = future

        def download():
            try:
                log.info('fetching %s/%s/%s', source, dataset, key)
                df = fetch()
                self.store.save(source, dataset, key, df)
                with self._cache_lock:
                    self.fetch_count += 1
                    self._retry_after.pop(cache_key, None)
                future.set_result(df)
            except Exception as exc:
                with self._cache_lock:
                    self._retry_after[cache_key] = time.monotonic() + 60
                if stored is None:
                    future.set_exception(exc)
                else:
                    log.warning('refresh of %s/%s/%s failed; using stored copy',
                                source, dataset, key, exc_info=True)
                    future.set_result(stored)
            finally:
                with self._cache_lock:
                    self._inflight.pop(cache_key, None)

        if background and stored is not None:
            if owner:
                threading.Thread(target=download, daemon=True, name='season-refresh').start()
            # This response contains the old snapshot even if the download just finished.
            return stored, True
        if owner:
            download()
        return future.result(), False

    def _season(self, name: str, season: int, refresh: bool = False) -> pd.DataFrame:
        spec = SEASONAL[name]
        return self._cached(spec.source, spec.dataset, season, partial(spec.fetch, season),
                            final_after=datetime(season, 11, 15), refresh=refresh)

    def _seasons(self, name: str, seasons: Seasons, refresh: bool = False,
                 where: Callable[[pd.DataFrame], pd.DataFrame] | None = None) -> pd.DataFrame:
        """Concatenate a seasonal dataset over ``seasons`` (clamped to its available range)."""
        first = SEASONAL[name].first
        frames = []
        for season in parse_seasons(seasons, self.current_season):
            if first <= season <= self.current_season:
                df = self._season(name, season, refresh)
                frames.append(where(df) if where and not df.empty else df)
        return _concat(frames)

    def _composite(self, name: str, seasons: Seasons, refresh: bool = False) -> pd.DataFrame:
        boards = COMPOSITE[name]
        return _concat(
            _merge_boards({b: self._seasons(b, season, refresh) for b in boards})
            for season in parse_seasons(seasons, self.current_season)
        )

    # ------------------------------------------------------------------ FanGraphs

    def batting(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """FanGraphs player batting seasons (all players, ~470 columns), 1871+."""
        return self._seasons('batting', seasons, refresh)

    def pitching(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """FanGraphs player pitching seasons (all players, ~540 columns), 1871+."""
        return self._seasons('pitching', seasons, refresh)

    def team_batting(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """FanGraphs team batting seasons, 1871+."""
        return self._seasons('team_batting', seasons, refresh)

    def team_pitching(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """FanGraphs team pitching seasons, 1871+."""
        return self._seasons('team_pitching', seasons, refresh)

    def prospects(self, season: int, refresh: bool = False) -> pd.DataFrame:
        frame = self._cached('fangraphs', 'prospects', season, partial(prospects.board, season),
                             final_after=None, refresh=refresh)
        if not frame.empty and not {'scouting_report', 'graduated', 'Age'}.issubset(frame.columns):
            frame = self._cached('fangraphs', 'prospects', season, partial(prospects.board, season),
                                 final_after=None, refresh=True)
        return frame.loc[~frame['graduated']].copy() if not frame.empty else frame

    def pipeline_prospects(self, season: int, group: str = 'top100', refresh: bool = False) -> pd.DataFrame:
        """MLB Pipeline reports and projected grades, cached separately by season/board."""
        return self._cached('mlb', 'pipeline', f'{season}_{group}', partial(pipeline.board, season, group),
                            final_after=None, max_age=timedelta(hours=12), refresh=refresh)

    def prospect_stats(self, season: int, kind: str = 'bat', refresh: bool = False) -> pd.DataFrame:
        if kind not in ('bat', 'pit'):
            raise ValueError('kind must be bat or pit')
        return self._cached('fangraphs', 'minor_league', f'{season}_{kind}',
                            partial(prospects.minor_stats, season, kind),
                            final_after=datetime(season, 11, 15), refresh=refresh)

    def projections(self, kind: str = 'bat', system: str = 'steamer', refresh: bool = False) -> pd.DataFrame:
        """Current FanGraphs projections; ``kind`` is 'bat' or 'pit', ``system`` one of ``PROJECTION_SYSTEMS``."""
        stored = self.store.load('fangraphs', 'projections', f'{system}_{kind}')
        # Upgrade old snapshots once so their season comes from the provider, not the calendar.
        refresh = refresh or (stored is not None and not stored.attrs.get('projection_season_checked'))
        return self._cached('fangraphs', 'projections', f'{system}_{kind}',
                            partial(fangraphs.projections, kind, system), final_after=None, refresh=refresh)

    # ------------------------------------------------------------------ Savant / Statcast

    def savant(self, board: str, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """One raw Savant leaderboard (see ``savant.LEADERBOARDS``), e.g. 'pitcher_arsenal'."""
        if board not in savant.LEADERBOARDS:
            raise KeyError(f'unknown Savant leaderboard {board!r}; choose from {list(savant.LEADERBOARDS)}')
        return self._seasons(board, seasons, refresh)

    def statcast_batting(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Expected stats + exit velocity/barrels + sprint speed + bat tracking per batter, 2015+."""
        return self._composite('statcast_batting', seasons, refresh)

    def statcast_pitching(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Expected stats/xERA + exit velocity against + spin and velocity by pitch type per pitcher, 2015+."""
        return self._composite('statcast_pitching', seasons, refresh)

    def fielding(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Outs above average (2016+) + catcher framing and pop time per fielder."""
        return self._composite('fielding', seasons, refresh)

    def pitches(self, start: date | str, end: date | str | None = None, columns: list[str] | None = None,
                refresh: bool = False, chunk_days: int = 7) -> pd.DataFrame:
        """Pitch-level Statcast from ``start`` to ``end`` (inclusive), stored one file per day.

        Pass ``columns`` to keep memory down; only the requested days are loaded.
        """
        start = pd.Timestamp(start).date()
        end = min(pd.Timestamp(end or start).date(), date.today())
        days = [d.date() for d in pd.date_range(max(start, date(statcast.FIRST_SEASON, 3, 1)), end)]
        missing = [d for d in days if refresh or self._pitches_stale(d)]
        for chunk in _runs(missing, chunk_days):
            log.info('fetching statcast pitches %s..%s', chunk[0], chunk[-1])
            df = statcast.pitches(chunk[0], chunk[-1])
            self.fetch_count += 1
            game_day = df['game_date'].dt.date if not df.empty else None
            for d in chunk:
                day = df[game_day == d].reset_index(drop=True) if game_day is not None else pd.DataFrame()
                self.store.save('statcast', 'pitches', d.isoformat(), day)
        frames = (self.store.load('statcast', 'pitches', d.isoformat()) for d in days)
        return _concat(f[columns] if columns and not f.empty else f for f in frames)

    def _pitches_stale(self, day: date) -> bool:
        updated = self.store.updated_at('statcast', 'pitches', day.isoformat())
        if updated is None:
            return True
        final = updated >= datetime.combine(day + timedelta(days=2), datetime.min.time())
        return not final and datetime.now() - updated >= self.stale_after

    # ------------------------------------------------------------------ Baseball-Reference

    def bref_batting(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Baseball-Reference player batting seasons, 2008+."""
        return self._seasons('bref_batting', seasons, refresh)

    def bref_pitching(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Baseball-Reference player pitching seasons, 2008+."""
        return self._seasons('bref_pitching', seasons, refresh)

    # ------------------------------------------------------------------ MLB StatsAPI

    def teams(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """MLB clubs per season with StatsAPI ``team_id``."""
        return self._seasons('teams', seasons, refresh)

    def standings(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Regular-season standings, 1901+."""
        return self._seasons('standings', seasons, refresh)

    def schedule(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Regular-season games with scores and probable pitchers."""
        return self._seasons('schedule', seasons, refresh)

    def rosters(self, seasons: Seasons = None, refresh: bool = False) -> pd.DataFrame:
        """Every player on each club's full-season roster, with bio fields."""
        return self._seasons('rosters', seasons, refresh)

    def season_dates(self, season: int) -> tuple[date, date]:
        """Regular-season (start, end) dates."""
        info = self._cached('mlb', 'seasons', season, lambda: pd.DataFrame([mlb.season_info(season)]),
                            final_after=datetime(season, 11, 15)).iloc[0]
        return date.fromisoformat(info['regularSeasonStartDate']), date.fromisoformat(info['regularSeasonEndDate'])

    # ------------------------------------------------------------------ players

    def player_ids(self, refresh: bool = False) -> pd.DataFrame:
        """Chadwick register: ``mlbam_id``, ``IDfg``, ``bbref_id``, ``retro_id``, names, first/last season."""
        return self._cached('chadwick', 'register', 'all', chadwick.register, final_after=None,
                            max_age=timedelta(days=7), refresh=refresh)

    def search_players(self, query: str, limit: int = 10) -> pd.DataFrame:
        """Register rows whose name contains every word of ``query``, most recent players first."""
        ids = self.player_ids()
        names = ids['Name'].map(normalize_name)
        mask = pd.Series(True, index=ids.index)
        for word in normalize_name(query).split():
            mask &= names.str.contains(word, regex=False)
        return ids[mask].sort_values('last_season', ascending=False, na_position='last').head(limit)

    def _resolve(self, query: str | int) -> pd.Series:
        ids = self.player_ids()
        if isinstance(query, int) or str(query).strip().isdigit():
            n = int(query)
            hits = ids[ids['mlbam_id'].eq(n).fillna(False) | ids['IDfg'].eq(n).fillna(False)]
        else:
            target = normalize_name(query)
            hits = ids[ids['Name'].map(normalize_name) == target]
            if hits.empty:
                hits = self.search_players(query, limit=1)
        if hits.empty:
            raise KeyError(f'no player matches {query!r}')
        return hits.sort_values('last_season', ascending=False, na_position='last').iloc[0]

    def player(self, query: str | int) -> dict:
        """Profile for a name, MLBAM id or FanGraphs id: ``ids``, ``bio``, career ``batting`` / ``pitching`` rows."""
        row = self._resolve(query)
        mlbam_id, fg_id = row['mlbam_id'], row['IDfg']
        ids = {'mlbam_id': mlbam_id, 'IDfg': fg_id, 'bbref_id': row['bbref_id'], 'retro_id': row['retro_id']}
        ids = {k: (None if pd.isna(v) else v.item() if hasattr(v, 'item') else v) for k, v in ids.items()}
        first = int(row['first_season']) if pd.notna(row['first_season']) else fangraphs.FIRST_SEASON
        last = int(row['last_season']) if pd.notna(row['last_season']) else self.current_season
        if last >= self.current_season - 1:
            last = self.current_season  # register can lag a season behind

        def mine(df: pd.DataFrame) -> pd.DataFrame:
            by_fg = df['IDfg'].eq(ids['IDfg']) if ids['IDfg'] else False
            by_mlbam = df['mlbam_id'].eq(ids['mlbam_id']).fillna(False) if ids['mlbam_id'] else False
            return df[by_fg | by_mlbam]

        seasons = range(first, last + 1)
        bio = {}
        if ids['mlbam_id']:
            people = self._cached('mlb', 'people', ids['mlbam_id'], partial(mlb.people, [ids['mlbam_id']]),
                                  final_after=None, max_age=timedelta(days=30))
            bio = people.iloc[0].to_dict() if not people.empty else {}
        return {
            'name': row['Name'],
            'ids': ids,
            'bio': bio,
            'batting': self._seasons('batting', seasons, where=mine),
            'pitching': self._seasons('pitching', seasons, where=mine),
        }

    # ------------------------------------------------------------------ bulk

    def backfill(self, start: int, end: int | None = None, datasets: Iterable[str] = ('batting', 'pitching'),
                 sleep: float = 1.0, refresh: bool = False) -> pd.DataFrame:
        """Fill the store for every season in ``start..end`` and each dataset (see ``DATASETS``).

        Sleeps ``sleep`` seconds after each network fetch; failures are logged and skipped.
        Returns one row per (dataset, season) with status, rows and seconds.
        """
        end = min(end or self.current_season, self.current_season)
        names = [b for d in datasets for b in (COMPOSITE.get(d) or (d,))]
        unknown = [n for n in names if n not in SEASONAL]
        if unknown:
            raise KeyError(f'unknown datasets {unknown}; choose from {list(DATASETS)}')
        results = []
        for name in names:
            for season in range(max(start, SEASONAL[name].first), end + 1):
                before, t0 = self.fetch_count, time.monotonic()
                try:
                    rows, status = len(self._season(name, season, refresh)), 'ok'
                except Exception as exc:
                    log.error('backfill %s %s failed: %s', name, season, exc)
                    rows, status = 0, f'error: {exc}'
                fetched = self.fetch_count > before
                results.append({'dataset': name, 'season': season, 'status': status,
                                'fetched': fetched, 'rows': rows, 'seconds': round(time.monotonic() - t0, 1)})
                if fetched or status != 'ok':
                    log.info('backfill %s %s: %s, %d rows', name, season, status, rows)
                    time.sleep(sleep)
        return pd.DataFrame(results)


def _runs(days: list[date], max_len: int) -> list[list[date]]:
    """Split sorted dates into runs of consecutive days, each at most ``max_len`` long."""
    runs: list[list[date]] = []
    for d in days:
        if runs and d - runs[-1][-1] == timedelta(days=1) and len(runs[-1]) < max_len:
            runs[-1].append(d)
        else:
            runs.append([d])
    return runs
