"""Shared singletons: the BaseballData store, the Yahoo session and per-league clients."""
import logging
import threading
from functools import lru_cache
from pathlib import Path

import pandas as pd

from bball import BaseballData, config
from bball.fantasy.yahoo import Yahoo, YahooSession
from bball.fantasy.yahoo import auth as yahoo_auth

from .cache import TTL_LEAGUES, cache

log = logging.getLogger(__name__)

SEASON = config.CURRENT_SEASON
CREDS_MISSING = 'Yahoo credentials not configured — place yahoo_oauth.json in secrets/'


class YahooUnavailable(Exception):
    """Yahoo cannot be used (no credentials, or auth failed). Mapped to HTTP 503."""


@lru_cache(maxsize=1)
def get_data() -> BaseballData:
    return BaseballData()


def creds_file() -> Path:
    return yahoo_auth.default_creds_file()


def yahoo_configured() -> bool:
    return creds_file().exists()


def require_yahoo() -> None:
    """Dependency: 503 unless Yahoo credentials are present."""
    if not yahoo_configured():
        raise YahooUnavailable(CREDS_MISSING)


_lock = threading.Lock()
_session: YahooSession | None = None
_clients: dict[str, Yahoo] = {}


def yahoo_session() -> YahooSession:
    """The shared, lazily-created Yahoo session."""
    global _session
    require_yahoo()
    with _lock:
        if _session is None:
            try:
                _session = YahooSession(creds_file())
            except Exception as e:
                raise YahooUnavailable(f'Yahoo authentication failed: {e}') from e
        return _session


def yahoo_client(league_id: str) -> Yahoo:
    """Fetched :class:`Yahoo` for one league (team key resolved once, then reused)."""
    session = yahoo_session()
    with _lock:
        yf = _clients.get(league_id)
    if yf is None:
        yf = Yahoo(league_id, season=SEASON, session=session).fetch()
        with _lock:
            _clients[league_id] = yf
    return yf


def yahoo_game_client() -> Yahoo:
    """League-less client for game-level calls (ADP)."""
    return Yahoo(season=SEASON, session=yahoo_session())


def leagues_df(refresh: bool = False) -> pd.DataFrame:
    """:meth:`Yahoo.list_leagues` for the current season, cached TTL_LEAGUES."""
    session = yahoo_session()
    df, _ = cache.fetch('leagues', TTL_LEAGUES,
                        lambda: Yahoo.list_leagues(season=SEASON, session=session), refresh)
    return df
