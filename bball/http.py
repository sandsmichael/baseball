"""Shared HTTP session: one identity, retries with backoff, and a polite per-host pace."""
import logging
import threading
import time
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from bball import config

log = logging.getLogger(__name__)

# Minimum seconds between requests to the same host. FanGraphs' Cloudflare front
# challenges clients that exceed roughly 30 requests a minute.
MIN_INTERVAL = {
    'www.mlb.com': 1.0,
    'www.fangraphs.com': 4.0,
    'www.baseball-reference.com': 4.0,
    'baseballsavant.mlb.com': 1.0,
    'statsapi.mlb.com': 0.2,
}
RETRY_STATUS = {429, 502, 503, 504}  # FanGraphs answers 500 for unpublished projections
RETRIES = 3
BACKOFF = 20.0  # seconds before the first retry; doubles each attempt

_session: requests.Session | None = None
_last_request: dict[str, float] = {}
_lock = threading.Lock()


def session() -> requests.Session:
    """The process-wide session (created on first use); retries connection errors itself."""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers['User-Agent'] = config.USER_AGENT
        adapter = HTTPAdapter(max_retries=Retry(total=3, status=0, backoff_factor=2))
        _session.mount('https://', adapter)
        _session.mount('http://', adapter)
    return _session


def _throttle(host: str) -> None:
    interval = MIN_INTERVAL.get(host, 0.0)
    with _lock:
        wait = _last_request.get(host, 0.0) + interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.monotonic()


def get(url: str, params: dict | None = None, timeout: float = 120) -> requests.Response:
    """GET ``url`` politely, backing off on 429/5xx; raises ``requests.HTTPError`` on final failure."""
    host = urlparse(url).netloc
    for attempt in range(RETRIES + 1):
        _throttle(host)
        log.debug('GET %s %s', url, params or '')
        resp = session().get(url, params=params, timeout=timeout)
        if resp.status_code not in RETRY_STATUS or attempt == RETRIES:
            break
        wait = BACKOFF * 2 ** attempt
        log.warning('%s returned %d; retrying in %.0fs', host, resp.status_code, wait)
        time.sleep(wait)
    resp.raise_for_status()
    return resp


def get_json(url: str, params: dict | None = None, timeout: float = 120):
    """GET and decode JSON."""
    return get(url, params, timeout).json()
