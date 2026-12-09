"""Yahoo OAuth: credentials file handling, PKCE browser login, token refresh.

One-time setup
--------------
1. Create an app at https://developer.yahoo.com/apps/create/
   (Installed Application, redirect URI ``https://localhost``, Fantasy Sports read/write).
2. Put credentials in ``.env`` at the repo root (``Key: "Value"`` or ``KEY=value`` lines)::

       Client_ID: "..."
       Client_Secret: "..."
       Yahoo_Email: "..."
       Yahoo_Password: "..."

3. Call :func:`init_auth` once. It writes ``secrets/yahoo_oauth.json`` and, if there is no
   refresh token yet, drives a Playwright browser through the Yahoo login/consent flow.
   Later runs only refresh the token.

yahoo_oauth's built-in refresh uses Basic auth with the consumer secret, which fails for
PKCE-issued tokens, so tokens are refreshed here with just ``client_id`` before
``OAuth2`` ever sees an expired token.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from bball.config import parse_env

log = logging.getLogger(__name__)

TOKEN_URL = 'https://api.login.yahoo.com/oauth2/get_token'
AUTH_URL = 'https://api.login.yahoo.com/oauth2/request_auth'
REDIRECT_URI = 'https://localhost'
FANTASY_WEB = 'https://baseball.fantasysports.yahoo.com/b1'
BROWSER_UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')
_BROWSER_ARGS = ['--disable-blink-features=AutomationControlled']
_TOKEN_LIFETIME = 3540  # treat tokens as expired one minute before Yahoo's 3600s

_EMAIL_SELECTORS = ['#login-username', 'input[name="username"]', 'input[type="email"]', 'input[name="login"]']
_PASSWORD_SELECTORS = ['#login-passwd', 'input[name="passwd"]', 'input[type="password"]', 'input[name="password"]']


# ── Paths ─────────────────────────────────────────────────────────────────────

def _config():
    from bball import config  # imported lazily so pure helpers work without the core package
    return config


def default_creds_file() -> Path:
    """``secrets/yahoo_oauth.json``."""
    return Path(_config().SECRETS_DIR) / 'yahoo_oauth.json'


def default_browser_state() -> Path:
    """``secrets/yahoo_browser_state.json`` (Playwright cookies/local storage)."""
    return Path(_config().SECRETS_DIR) / 'yahoo_browser_state.json'


def default_env_file() -> Path:
    """``.env`` at the repo root."""
    return Path(_config().REPO_ROOT) / '.env'


# ── Env & credentials file ────────────────────────────────────────────────────

def load_env(path: str | Path | None = None) -> dict[str, str]:
    """Read the ``.env`` file (default: repo root)."""
    return parse_env(Path(path or default_env_file()).read_text())


def load_creds(creds_file: str | Path) -> dict:
    """Load the credentials JSON, repairing trailing junk yahoo_oauth sometimes appends."""
    path = Path(creds_file)
    raw = path.read_text()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        obj, _ = json.JSONDecoder().raw_decode(raw.strip())
        save_creds(path, obj)
        return obj


def save_creds(creds_file: str | Path, data: dict) -> None:
    path = Path(creds_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def has_refresh_token(creds_file: str | Path) -> bool:
    return Path(creds_file).exists() and bool(load_creds(creds_file).get('refresh_token'))


def token_is_expired(creds_file: str | Path) -> bool:
    """True if the access token is missing, unreadable, or expires within a minute."""
    try:
        return time.time() - load_creds(creds_file).get('token_time', 0) > _TOKEN_LIFETIME
    except (OSError, ValueError):
        return True


def _store_tokens(creds_file: str | Path, creds: dict, tokens: dict) -> None:
    creds.update({
        'access_token': tokens['access_token'],
        'refresh_token': tokens.get('refresh_token', creds.get('refresh_token', '')),
        'token_type': tokens.get('token_type', 'bearer'),
        'token_expires_in': tokens.get('expires_in', 3600),
        'token_time': time.time(),
    })
    if 'xoauth_yahoo_guid' in tokens:
        creds['xoauth_yahoo_guid'] = tokens['xoauth_yahoo_guid']
    save_creds(creds_file, creds)


def refresh_tokens(creds_file: str | Path) -> bool:
    """Refresh the access token with the saved refresh token (PKCE-compatible).

    Returns False if there is no refresh token / client id or Yahoo rejects the refresh.
    """
    if not Path(creds_file).exists():
        return False
    creds = load_creds(creds_file)
    refresh, client_id = creds.get('refresh_token'), creds.get('consumer_key')
    if not refresh or not client_id:
        return False
    resp = requests.post(TOKEN_URL, timeout=30, data={
        'grant_type': 'refresh_token', 'refresh_token': refresh,
        'client_id': client_id, 'redirect_uri': REDIRECT_URI,
    })
    tokens = resp.json() if resp.status_code == 200 else {}
    if 'access_token' not in tokens:
        log.warning('Yahoo token refresh failed (HTTP %s)', resp.status_code)
        return False
    _store_tokens(creds_file, creds, tokens)
    return True


def ensure_fresh_token(creds_file: str | Path) -> None:
    """Refresh if expired; raise if the refresh token no longer works."""
    if token_is_expired(creds_file) and not refresh_tokens(creds_file):
        raise RuntimeError('Yahoo access token expired and refresh failed. '
                           'Run bball.fantasy.yahoo.init_auth() to log in again.')


# ── PKCE browser login ────────────────────────────────────────────────────────

def pkce_pair() -> tuple[str, str]:
    """Return ``(code_verifier, code_challenge)`` for the S256 PKCE flow."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b'=').decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return verifier, challenge


def is_2fa_page(url: str) -> bool:
    """True only for 2FA challenge pages — not the password page (``challenge/password``)."""
    return 'challenge-selector' in url or 'challenge/verify' in url


def auth_code_from_url(url: str) -> str | None:
    """Extract ``code`` from the ``https://localhost?code=...`` redirect."""
    if 'localhost' not in url or 'code=' not in url:
        return None
    return parse_qs(urlparse(url).query).get('code', [None])[0]


def run_in_thread(fn: Callable[[], Any], timeout: float) -> Any:
    """Run ``fn`` in a fresh thread with its own event loop.

    Playwright's sync API refuses to run inside a running asyncio loop (Jupyter, FastAPI),
    so browser work always happens on a worker thread.
    """
    result: dict[str, Any] = {}

    def task() -> None:
        asyncio.set_event_loop(asyncio.new_event_loop())
        try:
            result['value'] = fn()
        except Exception as e:  # re-raised on the caller's thread
            result['error'] = e

    t = threading.Thread(target=task, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise RuntimeError(f'Browser task timed out after {timeout:.0f}s')
    if 'error' in result:
        raise result['error']
    return result.get('value')


def _first_selector(page, selectors: list[str], timeout: int = 3000) -> str | None:
    for sel in selectors:
        try:
            page.wait_for_selector(sel, timeout=timeout)
            return sel
        except Exception:
            continue
    return None


def _login_and_consent(page, auth_url: str, email: str, password: str, headless: bool) -> str | None:
    """Drive one login attempt; return the auth code, or None if headless hit 2FA."""
    code: dict[str, str] = {}

    def capture(url: str) -> None:
        if c := auth_code_from_url(url):
            code['code'] = c

    page.on('request', lambda r: capture(r.url))
    page.on('framenavigated', lambda f: capture(f.url))
    page.goto(auth_url, wait_until='domcontentloaded', timeout=30000)
    page.wait_for_timeout(2000)

    if sel := _first_selector(page, _EMAIL_SELECTORS):
        page.fill(sel, email)
        page.keyboard.press('Enter')
        page.wait_for_url(lambda u: 'challenge/password' in u or 'consent' in u or is_2fa_page(u),
                          timeout=15000)
        page.wait_for_timeout(1500)

    if sel := _first_selector(page, _PASSWORD_SELECTORS):
        page.fill(sel, password)
        page.keyboard.press('Enter')
        try:
            page.wait_for_url(lambda u: 'challenge/password' not in u, timeout=15000)
        except Exception as e:
            # Yahoo may redirect straight to https://localhost; the request hook has the code.
            if 'ERR_CONNECTION' not in str(e):
                raise
        page.wait_for_timeout(1000)

    if is_2fa_page(page.url):
        if headless:
            return None
        if btn := page.query_selector('button[name="index"][value="1"]'):
            btn.click()
            log.info('2FA push sent — approve it on your device')
        else:
            log.info('2FA required — complete it in the browser window')
        for _ in range(300):
            if not is_2fa_page(page.url):
                break
            time.sleep(1)
        else:
            raise RuntimeError('2FA timed out after 5 minutes')

    if 'consent' in page.url or 'authorize' in page.url:
        # The Agree button starts disabled until the page is scrolled.
        page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
        page.wait_for_timeout(1500)
        page.evaluate("""() => {
            const b = document.querySelector('button[name="agree"]')
                   || document.querySelector('input[name="agree"]')
                   || document.querySelector('[value="agree"]');
            if (b) { b.removeAttribute('disabled'); b.click(); }
        }""")
        page.wait_for_timeout(3000)

    deadline = time.time() + 15
    while 'code' not in code and time.time() < deadline:
        page.wait_for_timeout(500)
    return code.get('code')


def get_oauth_code(consumer_key: str, email: str, password: str,
                   browser_state: str | Path | None = None) -> tuple[str, str]:
    """Complete the Yahoo consent flow in Playwright; return ``(auth_code, code_verifier)``.

    Tries headless with saved browser state first, then a visible browser (needed for 2FA).
    """
    state = Path(browser_state or default_browser_state())
    verifier, challenge = pkce_pair()
    auth_url = f'{AUTH_URL}?' + urlencode({
        'client_id': consumer_key, 'redirect_uri': REDIRECT_URI, 'response_type': 'code',
        'code_challenge': challenge, 'code_challenge_method': 'S256',
    })

    def task() -> str:
        from playwright.sync_api import sync_playwright
        attempts = ([True] if state.exists() else []) + [False]
        with sync_playwright() as pw:
            for headless in attempts:
                browser = pw.chromium.launch(headless=headless, args=_BROWSER_ARGS)
                ctx = browser.new_context(storage_state=str(state) if headless else None,
                                          user_agent=BROWSER_UA, locale='en-US')
                page = ctx.new_page()
                try:
                    code = _login_and_consent(page, auth_url, email, password, headless)
                    if code:
                        state.parent.mkdir(parents=True, exist_ok=True)
                        ctx.storage_state(path=str(state))
                        return code
                    if not headless:
                        shot = state.parent / 'yahoo_auth_debug.png'
                        page.screenshot(path=str(shot))
                        raise RuntimeError(f'Could not extract OAuth code — screenshot saved to {shot}')
                    log.info('Headless login needs 2FA; retrying with a visible browser')
                except Exception as e:
                    if not headless:
                        raise
                    log.info('Headless login failed (%s); retrying with a visible browser', e)
                finally:
                    browser.close()
        raise RuntimeError('Yahoo login failed')

    return run_in_thread(task, timeout=400), verifier


def browser_login(consumer_key: str, email: str, password: str, creds_file: str | Path,
                  browser_state: str | Path | None = None) -> None:
    """Run the PKCE browser flow and save the resulting tokens to ``creds_file``."""
    log.info('Launching browser for Yahoo OAuth')
    code, verifier = get_oauth_code(consumer_key, email, password, browser_state)
    resp = requests.post(TOKEN_URL, timeout=30,
                         headers={'Content-Type': 'application/x-www-form-urlencoded'},
                         data={'grant_type': 'authorization_code', 'code': code,
                               'redirect_uri': REDIRECT_URI, 'client_id': consumer_key,
                               'code_verifier': verifier})
    resp.raise_for_status()
    _store_tokens(creds_file, load_creds(creds_file), resp.json())
    log.info('Tokens saved to %s', creds_file)


def init_auth(env_file: str | Path | None = None, creds_file: str | Path | None = None) -> Path:
    """One-call setup: copy app credentials from ``.env`` into ``creds_file`` and get tokens.

    Uses the refresh token when one exists; otherwise runs the browser login.
    Returns the credentials path for :class:`~bball.fantasy.yahoo.client.Yahoo`.
    """
    logging.getLogger('yahoo_oauth').setLevel(logging.WARNING)
    creds_file = Path(creds_file or default_creds_file())
    env = load_env(env_file)
    creds = load_creds(creds_file) if creds_file.exists() else {}
    creds['consumer_key'] = env['Client_ID']
    if env.get('Client_Secret'):
        creds['consumer_secret'] = env['Client_Secret']
    save_creds(creds_file, creds)

    if not (has_refresh_token(creds_file) and refresh_tokens(creds_file)):
        browser_login(creds['consumer_key'], env.get('Yahoo_Email', ''),
                      env.get('Yahoo_Password', ''), creds_file)
    return creds_file


# ── Logged-in browser session for write actions ───────────────────────────────

def ensure_web_login(page, league_id: str, env_file: str | Path | None = None) -> None:
    """Open the league page, logging in with ``.env`` credentials if the session expired."""
    env = load_env(env_file)
    page.goto(f'{FANTASY_WEB}/{league_id}', wait_until='domcontentloaded', timeout=30000)
    page.wait_for_timeout(2000)
    for selectors, value, wait in ((_EMAIL_SELECTORS[:3], env.get('Yahoo_Email', ''), 2000),
                                   (_PASSWORD_SELECTORS[:3], env.get('Yahoo_Password', ''), 3000)):
        for sel in selectors:
            if el := page.query_selector(sel):
                el.fill(value)
                page.keyboard.press('Enter')
                page.wait_for_timeout(wait)
                break
    log.debug('Yahoo web session at %s', page.url)


def run_browser_action(league_id: str, action: Callable[[Any], Any], timeout: float = 120,
                       browser_state: str | Path | None = None) -> Any:
    """Run ``action(page)`` in a visible, logged-in Yahoo Fantasy browser session.

    Session state is reloaded from and saved back to ``browser_state``; on failure a
    screenshot is written next to it (``yahoo_action_debug.png``).
    """
    state = Path(browser_state or default_browser_state())

    def task() -> Any:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=False, args=_BROWSER_ARGS)
            ctx = browser.new_context(storage_state=str(state) if state.exists() else None,
                                      user_agent=BROWSER_UA, locale='en-US')
            page = ctx.new_page()
            try:
                ensure_web_login(page, league_id)
                value = action(page)
                state.parent.mkdir(parents=True, exist_ok=True)
                ctx.storage_state(path=str(state))
                return value
            except Exception:
                state.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(state.parent / 'yahoo_action_debug.png'))
                raise
            finally:
                browser.close()

    return run_in_thread(task, timeout)
