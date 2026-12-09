"""Yahoo Fantasy Sports API client.

    from bball.fantasy.yahoo import Yahoo

    yf = Yahoo(league_id='12345').fetch()
    yf.roster, yf.standings, yf.matchup
    yf.free_agents(position='SP', count=25)
    yf.add('Pete Alonso', drop='Nathaniel Lowe')
    yf.swap('Aaron Judge', 'Bench Guy')

Reads go through the REST API. Add/drop/move/swap are performed by driving the Yahoo
web UI in Playwright (see :func:`~bball.fantasy.yahoo.auth.run_browser_action`);
trades are POSTed to the API.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import pandas as pd
from yahoo_oauth import OAuth2

from ..names import is_pitcher
from . import auth
from . import parsing as yp

log = logging.getLogger(__name__)

API_BASE = 'https://fantasysports.yahooapis.com/fantasy/v2'
GAME_CODE = 'mlb'
SCORING_LABELS = {'head': 'categories', 'headpoint': 'points', 'roto': 'roto'}
LEAGUE_COLUMNS = ['league_id', 'team_name', 'name', 'scoring_method', 'num_teams', 'draft_status', 'league_key']


def _today() -> str:
    return date.today().isoformat()


def _frame(rows: list[dict], columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame(columns=columns)


class YahooSession:
    """Authenticated HTTP session against the Fantasy API; refreshes tokens transparently.

    Share one session across many :class:`Yahoo` instances (e.g. one per league).
    """

    def __init__(self, creds_file: str | Path | None = None):
        self.creds_file = Path(creds_file or auth.default_creds_file())
        logging.getLogger('yahoo_oauth').setLevel(logging.WARNING)
        auth.ensure_fresh_token(self.creds_file)
        self._oauth = OAuth2(None, None, from_file=str(self.creds_file))
        self._game_keys: dict[int, str] = {}

    def _request(self, method: str, path: str, xml: str | None = None) -> dict:
        if auth.token_is_expired(self.creds_file):
            auth.ensure_fresh_token(self.creds_file)
            self._oauth = OAuth2(None, None, from_file=str(self.creds_file))
        kwargs: dict[str, Any] = {}
        if xml is not None:
            kwargs = {'data': xml.encode(), 'headers': {'Content-Type': 'application/xml'}}
        resp = self._oauth.session.request(method, f'{API_BASE}{path}?format=json', **kwargs)
        resp.raise_for_status()
        return resp.json()

    def get(self, path: str) -> dict:
        """GET ``path`` (relative to ``/fantasy/v2``) and return parsed JSON."""
        return self._request('GET', path)

    def post(self, path: str, xml: str) -> dict:
        return self._request('POST', path, xml)

    def put(self, path: str, xml: str) -> dict:
        return self._request('PUT', path, xml)

    def game_key(self, season: int) -> str:
        """MLB game key for ``season`` (it changes every year)."""
        if season not in self._game_keys:
            data = self.get(f'/games;game_codes={GAME_CODE};seasons={season}')
            self._game_keys[season] = data['fantasy_content']['games']['0']['game'][0]['game_key']
        return self._game_keys[season]


class Yahoo:
    """One league (and your team in it).

    Args:
        league_id:  Numeric id from the league URL (``.../b1/<league_id>``). Optional for
                    game-level calls such as :meth:`adp`.
        season:     Season year (default: current year).
        creds_file: OAuth credentials (default ``secrets/yahoo_oauth.json``).
        session:    Existing :class:`YahooSession` to reuse instead of ``creds_file``.
        league_key: Full league key (``'458.l.12345'``); skips the game-key lookup.
    """

    def __init__(self, league_id: str | int | None = None, season: int | None = None,
                 creds_file: str | Path | None = None, *, session: YahooSession | None = None,
                 league_key: str | None = None):
        self.session = session or YahooSession(creds_file)
        self.season = season or date.today().year
        self.league_key = league_key
        self.league_id = str(league_id) if league_id is not None else (
            league_key.split('.l.')[-1] if league_key else None)
        self.team_key: str | None = None

    # ── HTTP ──────────────────────────────────────────────────────────────────

    def get(self, path: str) -> dict:
        return self.session.get(path)

    def post(self, path: str, xml: str) -> dict:
        return self.session.post(path, xml)

    def put(self, path: str, xml: str) -> dict:
        return self.session.put(path, xml)

    @property
    def game_key(self) -> str:
        if self.league_key:
            return self.league_key.split('.l.')[0]
        return self.session.game_key(self.season)

    # ── Bootstrap ─────────────────────────────────────────────────────────────

    def fetch(self) -> Yahoo:
        """Resolve league and team keys. Returns self."""
        if not self.league_id:
            raise ValueError('league_id is required for league operations')
        self.league_key = self.league_key or f'{self.game_key}.l.{self.league_id}'
        team = yp.my_team(self.teams())
        if team is None:
            raise RuntimeError(f'No team owned by you in league {self.league_id}. '
                               'Check the league id and that this app is authorized.')
        self.team_key = team['team_key']
        return self

    def _require(self) -> None:
        if self.team_key is None:
            self.fetch()

    @property
    def team_id(self) -> str:
        self._require()
        return self.team_key.split('.')[-1]

    # ── League / team reads ───────────────────────────────────────────────────

    def teams(self) -> list[dict]:
        """All teams in the league as flat property dicts (team_key, name, ...)."""
        return yp.league_teams(self.get(f'/league/{self.league_key}/teams'))

    def settings(self) -> dict:
        """Raw ``/league/{key}/settings`` JSON."""
        self._require()
        return self.get(f'/league/{self.league_key}/settings')

    def roster_frame(self, team_key: str | None = None, day: str | None = None,
                     starting_status: bool = False) -> pd.DataFrame:
        """Full roster for a team on a date (default: yours, today).

        Columns: slot, name, team, positions, status, player_key, eligible_positions (list),
        is_starting ('1' confirmed in lineup, '0' confirmed out, None unknown — only
        populated when ``starting_status``), pct_owned, headshot_url. Sorted by slot.
        """
        self._require()
        out = ';out=starting_status' if starting_status else ''
        rows = yp.roster_players(self.get(f'/team/{team_key or self.team_key}/roster;date={day or _today()}{out}'))
        cols = [*yp.ROSTER_COLUMNS, 'eligible_positions', 'is_starting', 'pct_owned', 'headshot_url']
        return _frame(rows, cols).sort_values('slot').reset_index(drop=True)

    @property
    def roster(self) -> pd.DataFrame:
        """Your roster today: slot, name, team, positions, status, player_key."""
        return self.roster_frame()[yp.ROSTER_COLUMNS]

    @property
    def standings(self) -> pd.DataFrame:
        """League standings: rank, team, wins, losses, ties, pct, gb."""
        self._require()
        data = self.get(f'/league/{self.league_key}/standings')
        teams = data['fantasy_content']['league'][1]['standings'][0]['teams']
        rows = []
        for i, t in enumerate(yp.collection(teams, 'team')):
            info, s = yp.flat(t[0]), yp.sub(t, 'team_standings', {})
            ot = s.get('outcome_totals', {})
            rows.append({
                'rank': yp.to_int(s.get('rank'), i + 1),
                'team': info.get('name', ''),
                'wins': yp.to_int(ot.get('wins')),
                'losses': yp.to_int(ot.get('losses')),
                'ties': yp.to_int(ot.get('ties')),
                'pct': yp.to_float(ot.get('percentage')),
                'gb': s.get('games_back', '-'),
            })
        df = _frame(rows, ['rank', 'team', 'wins', 'losses', 'ties', 'pct', 'gb'])
        return df.sort_values('rank').reset_index(drop=True)

    @property
    def matchup(self) -> dict:
        """Current week's matchup: week, start, end, you, opponent, opponent_key ({} if none)."""
        self._require()
        data = self.get(f'/team/{self.team_key}/matchups')
        for m in yp.collection(data['fantasy_content']['team'][1]['matchups'], 'matchup'):
            if m.get('status') not in ('midevent', 'preevent'):
                continue
            result = {'week': m.get('week'), 'start': m.get('week_start'), 'end': m.get('week_end')}
            for t in yp.collection(m['0']['teams'], 'team'):
                info = yp.flat(t[0])
                if info.get('team_key') == self.team_key:
                    result['you'] = info.get('name', '')
                else:
                    result['opponent'] = info.get('name', '')
                    result['opponent_key'] = info.get('team_key', '')
            return result
        return {}

    @property
    def opponent_roster(self) -> pd.DataFrame:
        """Roster of this week's opponent (same columns as :attr:`roster`)."""
        opp = self.matchup.get('opponent_key')
        if not opp:
            return _frame([], yp.ROSTER_COLUMNS)
        return self.roster_frame(opp)[yp.ROSTER_COLUMNS]

    def matchup_scores(self) -> dict | None:
        """Scoreboard for your current matchup with per-category comparison.

        Returns {week, opponent, start, end, status, my_points, opp_points,
        stats: [{stat_id, name, sort_order, mine, theirs, winning}]} or None.
        """
        self._require()
        try:
            categories = yp.stat_categories(self.settings())
        except (KeyError, IndexError, TypeError) as e:
            log.warning('Stat categories unavailable for %s: %s', self.league_key, e)
            categories = {}
        week, m = yp.find_matchup(self.get(f'/league/{self.league_key}/scoreboard'), self.team_key)
        return {'week': week, **yp.parse_matchup(m, self.team_key, categories)} if m else None

    def empty_slots(self) -> list[dict]:
        """Active roster slots with no player: [{slot, filled, expected, empty_count}]."""
        expected = yp.roster_positions(self.settings())
        filled = self.roster['slot'].value_counts().to_dict()
        return yp.empty_slots(expected, filled)

    def transactions(self, types: str = 'pending_trade,waiver') -> list[dict]:
        """Your pending waiver claims / trades (see :func:`parsing.parse_transactions`)."""
        self._require()
        return yp.parse_transactions(self.get(
            f'/league/{self.league_key}/transactions;types={types};team_key={self.team_key}'))

    def recent_transactions(self, count: int = 25) -> list[dict]:
        """League-wide recent transactions (adds, drops, trades)."""
        self._require()
        return yp.parse_transactions(self.get(f'/league/{self.league_key}/transactions;count={count}'))

    # ── Player lists ──────────────────────────────────────────────────────────

    def players(self, status: str | None = None, position: str | None = None, count: int = 25,
                start: int = 0, sort: str = 'AR', out: str | None = None,
                player_keys: list[str] | None = None, search: str | None = None) -> pd.DataFrame:
        """Generic ``/league/{key}/players`` query.

        ``status``: 'A' (all available), 'FA', 'W', 'T' (taken). ``out``: extra sub-resources,
        e.g. 'percent_owned', 'ownership'. Returns ``parsing.PLAYER_ROW_COLUMNS`` plus
        ownership_type / owner_team_name when ownership is requested.
        """
        self._require()
        filters = ''.join(f';{k}={v}' for k, v in (
            ('player_keys', ','.join(player_keys) if player_keys else None),
            ('search', quote_plus(search) if search else None),
            ('status', status), ('position', position),
            ('count', None if player_keys else count), ('start', start or None),
            ('sort', None if (player_keys or search) else sort), ('out', out),
        ) if v is not None)
        data = self.get(f'/league/{self.league_key}/players{filters}')
        rows = yp.league_players(data)
        cols = list(yp.PLAYER_ROW_COLUMNS)
        if out and 'ownership' in out:
            cols += ['ownership_type', 'owner_team_name']
            players = data['fantasy_content']['league'][1]['players']
            for row, p in zip(rows, yp.collection(players, 'player'), strict=True):
                own = yp.flat(yp.sub(p, 'ownership', {}))
                row['ownership_type'] = own.get('ownership_type', 'freeagents')
                row['owner_team_name'] = own.get('owner_team_name') or None
        return _frame(rows, cols)

    def _players_all(self, status: str, position: str | None) -> pd.DataFrame:
        frames, start, per_page = [], 0, 25
        while True:
            df = self.players(status, position, count=per_page, start=start)
            frames.append(df)
            if len(df) < per_page:
                return pd.concat(frames, ignore_index=True)[yp.PLAYER_COLUMNS]
            start += per_page

    def free_agents(self, position: str | None = None, count: int | None = None) -> pd.DataFrame:
        """Free agents by Yahoo rank; ``count=None`` paginates through all of them."""
        if count is None:
            return self._players_all('FA', position)
        return self.players('FA', position, count=count)[yp.PLAYER_COLUMNS]

    def waivers(self, position: str | None = None, count: int | None = None) -> pd.DataFrame:
        """Players on waivers by Yahoo rank; ``count=None`` paginates through all of them."""
        if count is None:
            return self._players_all('W', position)
        return self.players('W', position, count=count)[yp.PLAYER_COLUMNS]

    def search(self, name: str, count: int | None = None) -> pd.DataFrame:
        """Search all players by name: name, team, positions, status, player_key, headshot_url."""
        return self.players(search=name, count=count or 25)[[*yp.PLAYER_COLUMNS, 'headshot_url']]

    def available(self, status: str = 'W', position: str | None = None, count: int = 50) -> pd.DataFrame:
        """Available players with ownership: name, team, positions, status, player_key,
        pct_owned, is_pitcher. ``status`` 'W' (waivers), 'FA' or 'A' (both)."""
        df = self.players(status, position, count=count, out='percent_owned')
        df = df[[*yp.PLAYER_COLUMNS, 'pct_owned']].copy()
        df['is_pitcher'] = df['positions'].map(is_pitcher)
        return df

    def top_available(self, n: int = 100, position: str | None = None) -> pd.DataFrame:
        """Top ``n`` waiver players (by Yahoo rank) re-sorted by % rostered."""
        df = self.available('W', position, count=n)
        return df.drop(columns=['player_key', 'is_pitcher']).sort_values(
            'pct_owned', ascending=False).reset_index(drop=True)

    def ownership(self, player_key: str) -> dict:
        """{ownership_type ('team'|'waivers'|'freeagents'), owner_team_name, pct_owned}."""
        df = self.players(player_keys=[player_key], out='ownership,percent_owned')
        if df.empty:
            return {'ownership_type': 'freeagents', 'owner_team_name': None, 'pct_owned': None}
        r = df.iloc[0]
        return {'ownership_type': r['ownership_type'], 'owner_team_name': r['owner_team_name'],
                'pct_owned': float(r['pct_owned'])}

    # ── Lookups ───────────────────────────────────────────────────────────────

    def find_player(self, name: str) -> tuple[str, str]:
        """League-wide name search → ``(player_key, full_name)``; ValueError if none."""
        df = self.players(search=name)
        if df.empty:
            raise ValueError(f'Player not found: {name!r}')
        return df.iloc[0]['player_key'], df.iloc[0]['name']

    def find_team(self, name: str) -> str:
        """team_key of the first team whose name contains ``name`` (case-insensitive)."""
        self._require()
        for t in self.teams():
            if name.lower() in t.get('name', '').lower():
                return t['team_key']
        raise ValueError(f'Team not found: {name!r}')

    def roster_slot(self, name: str, day: str | None = None) -> tuple[str, str, list[str]]:
        """Find a player on your roster (substring match) → (player_key, slot, eligible_positions)."""
        df = self.roster_frame(day=day)
        hit = df[df['name'].str.lower().str.contains(name.lower(), regex=False)]
        if hit.empty:
            raise ValueError(f'{name!r} is not on your roster')
        r = hit.iloc[0]
        return r['player_key'], r['slot'], list(r['eligible_positions'])

    # ── Transactions ──────────────────────────────────────────────────────────

    def _browser(self, action) -> Any:
        return auth.run_browser_action(self.league_id, action)

    @staticmethod
    def _click_first(page, selectors: list[str]) -> None:
        for sel in selectors:
            if btn := page.query_selector(sel):
                btn.click()
                page.wait_for_timeout(2000)
                return

    def add(self, player: str, *, drop: str | None = None, faab: int | None = None) -> None:
        """Add a player (optionally dropping one) via the web UI. FAAB bids are not supported."""
        add_key, add_name = self.find_player(player)
        url = f'{auth.FANTASY_WEB}/{self.league_id}/addplayer?apid={add_key.split(".")[-1]}'
        if drop is not None:
            url += f'&spid={self.roster_slot(drop)[0].split(".")[-1]}'
        if faab is not None:
            log.warning('FAAB bid ignored: not supported via browser automation')

        def action(page) -> None:
            page.goto(url, wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(2000)
            self._click_first(page, ['button:has-text("Add")', 'a:has-text("Add")',
                                     'input[value="Add Player"]', '[data-action="add"]'])
            self._click_first(page, ['button:has-text("Add Player")', 'button:has-text("Confirm")',
                                     'button:has-text("Submit")', 'input[value="Confirm"]'])

        self._browser(action)
        log.info('Added %s%s', add_name, f', dropped {drop}' if drop else '')

    def drop(self, player: str) -> None:
        """Drop a player from your roster via the web UI."""
        player_id = self.roster_slot(player)[0].split('.')[-1]

        def action(page) -> None:
            page.goto(f'{auth.FANTASY_WEB}/{self.league_id}/addplayer?apid=&spid={player_id}',
                      wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(2000)
            self._click_first(page, ['button:has-text("Drop")', 'a:has-text("Drop Player")',
                                     'input[value="Drop Player"]', '[data-action="drop"]'])
            self._click_first(page, ['button:has-text("Confirm")', 'button:has-text("Submit")',
                                     'input[value="Confirm"]'])

        self._browser(action)
        log.info('Dropped %s', player)

    def trade(self, give: list[str], receive: list[str], team: str) -> None:
        """Propose a trade: ``give`` from your roster, ``receive`` from ``team`` (name substring)."""
        their_key = self.find_team(team)
        give_keys = [self.roster_slot(p)[0] for p in give]
        receive_keys = [self.find_player(p)[0] for p in receive]
        self.post(f'/league/{self.league_key}/transactions',
                  yp.trade_xml(self.team_key, their_key, give_keys, receive_keys))
        log.info('Trade proposed to %s: %s for %s', team, give, receive)

    # ── Lineup ────────────────────────────────────────────────────────────────

    def _submit_roster_form(self, selections: dict[str, str], label: str) -> None:
        """Set ``<select name=player_id>`` values on the team page and submit the form."""
        js_sel = ', '.join(f"['{pid}', '{pos}']" for pid, pos in selections.items())

        def action(page) -> None:
            page.goto(f'{auth.FANTASY_WEB}/{self.league_id}/{self.team_id}',
                      wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(2000)
            result = page.evaluate(f"""() => {{
                const moves = [{js_sel}];
                for (const [pid, pos] of moves) {{
                    const sel = document.querySelector(`select[name="${{pid}}"]`);
                    if (!sel) return 'select_not_found:' + pid;
                    const opts = Array.from(sel.options).map(o => o.value);
                    if (!opts.includes(pos))
                        return 'invalid_position:' + pos + ' for ' + pid + ', valid:' + opts.join(',');
                }}
                for (const [pid, pos] of moves) document.querySelector(`select[name="${{pid}}"]`).value = pos;
                const form = document.getElementById('roster-edit-form');
                if (!form) return 'form_not_found';
                form.submit();
                return 'ok';
            }}""")
            if result != 'ok':
                raise RuntimeError(f'{label} failed: {result}')
            try:
                page.wait_for_load_state('domcontentloaded', timeout=15000)
            except Exception:
                pass  # navigation after submit sometimes never reports load; the form was sent

        self._browser(action)

    def move(self, player: str, position: str, for_date: str | None = None) -> None:
        """Move a player to a slot ('C', '1B', ..., 'OF', 'Util', 'SP', 'RP', 'P', 'BN', 'IL').

        The web roster form edits today's lineup; ``for_date`` only selects which roster
        snapshot is used to locate the player.
        """
        key, _, _ = self.roster_slot(player, for_date)
        self._submit_roster_form({key.split('.')[-1]: position}, f'Move {player!r} → {position!r}')
        log.info('Moved %s → %s', player, position)

    def bench(self, player: str, for_date: str | None = None) -> None:
        self.move(player, 'BN', for_date)

    def il(self, player: str, for_date: str | None = None) -> None:
        self.move(player, 'IL', for_date)

    def start(self, player: str, for_date: str | None = None) -> None:
        """Move a BN/IL player into the first eligible active slot that accepts him."""
        _, slot, eligibles = self.roster_slot(player, for_date)
        if slot not in yp.INACTIVE_SLOTS:
            log.info('%s is already active at %s', player, slot)
            return
        active = [p for p in eligibles if p not in yp.INACTIVE_SLOTS]
        if not active:
            raise ValueError(f'{player!r} has no active eligible positions (only: {eligibles})')
        for pos in active:
            try:
                self.move(player, pos, for_date)
                return
            except RuntimeError:
                continue
        raise ValueError(f'No open active slot for {player!r} (tried: {active}). '
                         'Use swap() to displace a player, or move() to pick a slot.')

    def swap(self, player1: str, player2: str, for_date: str | None = None) -> None:
        """Exchange two players' roster slots."""
        key1, slot1, _ = self.roster_slot(player1, for_date)
        key2, slot2, _ = self.roster_slot(player2, for_date)
        if slot1 == slot2:
            log.info('%s and %s are both in %s — nothing to swap', player1, player2, slot1)
            return
        self._submit_roster_form({key1.split('.')[-1]: slot2, key2.split('.')[-1]: slot1},
                                 f'Swap {player1!r} ↔ {player2!r}')
        log.info('Swapped %s (%s → %s) and %s (%s → %s)', player1, slot1, slot2, player2, slot2, slot1)

    def set_lineup(self, moves: list[tuple[str, str]], for_date: str | None = None) -> dict:
        """Set slots through the REST API: ``moves`` = [(player_key, position), ...].

        Requires an app with Fantasy write permission; the web-UI methods above do not.
        """
        self._require()
        return self.put(f'/team/{self.team_key}/roster', yp.lineup_xml(moves, for_date or _today()))

    # ── League discovery ──────────────────────────────────────────────────────

    @classmethod
    def list_leagues(cls, creds_file: str | Path | None = None, season: int | None = None,
                     session: YahooSession | None = None) -> pd.DataFrame:
        """Your MLB leagues for ``season``.

        Columns: league_id, team_name, name, scoring_method ('categories'|'points'|'roto'),
        num_teams, draft_status, league_key.
        """
        session = session or YahooSession(creds_file)
        season = season or date.today().year
        data = session.get(f'/users;use_login=1/games;game_codes={GAME_CODE};seasons={season}/leagues')
        games = data['fantasy_content']['users']['0']['user'][1]['games']
        rows = []
        for lg in yp.collection(games['0']['game'][1]['leagues'], 'league'):
            info = yp.flat(lg[0])
            team = yp.my_team(yp.league_teams(session.get(f'/league/{info["league_key"]}/teams'))) or {}
            rows.append({
                'league_id': info.get('league_id', ''),
                'team_name': team.get('name', ''),
                'name': info.get('name', ''),
                'scoring_method': SCORING_LABELS.get(info.get('scoring_type', ''), info.get('scoring_type', '')),
                'num_teams': info.get('num_teams', ''),
                'draft_status': info.get('draft_status', ''),
                'league_key': info['league_key'],
            })
        return _frame(rows, LEAGUE_COLUMNS)

    # ── Draft ─────────────────────────────────────────────────────────────────

    def adp(self, n: int = 300) -> pd.DataFrame:
        """Yahoo ADP for the top ``n`` players (game-level; no league needed).

        Columns: name, team, positions, adp, avg_round, pct_drafted (0-100); index ``rank`` from 1.
        """
        rows = []
        for start in range(0, n, 25):
            data = self.get(f'/game/{self.game_key}/players;sort=DA_AR;start={start};count=25;out=draft_analysis')
            players = data['fantasy_content']['game'][1]['players']
            if not isinstance(players, dict) or not players.get('count'):
                break
            for p in yp.collection(players, 'player'):
                row = yp.parse_player(p)
                da = yp.flat(yp.sub(p, 'draft_analysis', []))
                rows.append({
                    'name': row['name'], 'team': row['team'], 'positions': row['positions'],
                    'adp': yp.to_float(da.get('average_pick'), 999.0),
                    'avg_round': yp.to_float(da.get('average_round'), 999.0),
                    'pct_drafted': round(yp.to_float(da.get('percent_drafted')) * 100, 1),
                })
        df = _frame(rows, ['name', 'team', 'positions', 'adp', 'avg_round', 'pct_drafted'])
        df = df.sort_values('adp').head(n).reset_index(drop=True)
        df.index = pd.RangeIndex(1, len(df) + 1, name='rank')
        return df

    def draft_value(self, rankings: pd.DataFrame, n: int = 300) -> pd.DataFrame:
        """Yahoo ADP vs a ranking frame; see :func:`bball.fantasy.draft.draft_value`."""
        from ..draft import draft_value
        return draft_value(self.adp(n), rankings)

    def __repr__(self) -> str:
        if self.team_key:
            return f'Yahoo(league={self.league_key}, team={self.team_key})'
        return f'Yahoo(league_id={self.league_id!r}, season={self.season})'
