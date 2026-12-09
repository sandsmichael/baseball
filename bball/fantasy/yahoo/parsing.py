"""Pure helpers for Yahoo Fantasy API JSON (and the XML payloads we send back).

Yahoo's JSON is a "double array" format: a resource such as a player or team is a
list whose first element is a list of single-key dicts (the properties) and whose
later elements are dicts of sub-resources (``selected_position``, ``percent_owned``,
``team_standings`` ...). Collections are dicts keyed ``'count'``, ``'0'``, ``'1'``, ...
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

INJURED_STATUSES = frozenset({'IL', 'IL10', 'IL15', 'IL60', 'DL', 'DL15', 'DL60'})
# Statuses that still justify occupying an IL/NA slot.
UNAVAILABLE_STATUSES = INJURED_STATUSES | {'DTD', 'Suspension', 'NA'}
IL_SLOTS = frozenset({'IL', 'IL+', 'IL10', 'IL15', 'IL60', 'DL', 'DL15', 'DL60', 'NA', 'NA+', 'IR'})
INACTIVE_SLOTS = IL_SLOTS | {'BN'}
SLOT_ORDER = ['C', '1B', '2B', '3B', 'SS', 'CI', 'MI', 'OF', 'Util', 'SP', 'RP', 'P', 'BN', 'IL', 'IL+', 'NA']

PLAYER_COLUMNS = ['name', 'team', 'positions', 'status', 'player_key']
ROSTER_COLUMNS = ['slot', *PLAYER_COLUMNS]
PLAYER_ROW_COLUMNS = [*PLAYER_COLUMNS, 'eligible_positions', 'headshot_url', 'pct_owned', 'slot', 'is_starting']


# ── Generic structure ─────────────────────────────────────────────────────────

def flat(data: Any) -> dict:
    """Collapse a list of single-key dicts into one dict (dicts pass through)."""
    if isinstance(data, dict):
        return data
    out: dict = {}
    for item in data or []:
        if isinstance(item, dict):
            out.update(item)
    return out


def collection(obj: Any, key: str) -> Iterator[Any]:
    """Yield ``obj[str(i)][key]`` for a Yahoo collection; empty results come back as ``[]``."""
    if not isinstance(obj, dict):
        return
    for i in range(int(obj.get('count', 0))):
        yield obj[str(i)][key]


def sub(resource: list, name: str, default: Any = None) -> Any:
    """Return sub-resource ``name`` from a resource list (``resource[1:]``)."""
    for part in resource[1:]:
        if isinstance(part, dict) and name in part:
            return part[name]
    return default


# ── Scalars ───────────────────────────────────────────────────────────────────

def player_name(val: Any) -> str:
    """Full name from Yahoo's ``name`` property (dict or plain string)."""
    if isinstance(val, dict):
        return val.get('full') or f"{val.get('first', '')} {val.get('last', '')}".strip()
    return str(val)


def eligible_positions(ep: Any) -> list[str]:
    """Normalize ``eligible_positions`` to a plain list of position codes."""
    if isinstance(ep, list):
        out = []
        for x in ep:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict) and isinstance(x.get('position'), str):
                out.append(x['position'])
        return out
    if isinstance(ep, dict):
        p = ep.get('position', [])
        return [p] if isinstance(p, str) else list(p)
    return []


def percent_owned(resource: list) -> float:
    """Extract ``percent_owned.value`` (0-100) from a player resource; 0 if absent."""
    po = sub(resource, 'percent_owned', 0)
    if isinstance(po, (list, dict)):
        po = flat(po).get('value', 0)
    try:
        return float(po)
    except (TypeError, ValueError):
        return 0.0


def to_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def to_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ── Players & rosters ─────────────────────────────────────────────────────────

def parse_player(resource: list) -> dict:
    """Flatten a player resource into a row.

    Keys: name, team, positions, status, player_key, eligible_positions, headshot_url,
    pct_owned, slot (selected_position, '' if absent), is_starting ('1'/'0'/None).
    """
    info = flat(resource[0])
    start = sub(resource, 'starting_status', {})
    is_starting = flat(start).get('is_starting') if start else None
    return {
        'name': player_name(info.get('name', '')),
        'team': info.get('editorial_team_abbr', ''),
        'positions': info.get('display_position', ''),
        'status': info.get('status', '') or '',
        'player_key': info.get('player_key', ''),
        'eligible_positions': eligible_positions(info.get('eligible_positions', {})),
        'headshot_url': info.get('image_url', '') or '',
        'pct_owned': percent_owned(resource),
        'slot': flat(sub(resource, 'selected_position', [])).get('position', ''),
        'is_starting': None if is_starting is None else str(is_starting),
    }


def league_players(data: dict) -> list[dict]:
    """Parse ``/league/{key}/players...`` → list of player rows."""
    players = data['fantasy_content']['league'][1]['players']
    return [parse_player(p) for p in collection(players, 'player')]


def roster_players(data: dict) -> list[dict]:
    """Parse ``/team/{key}/roster...`` → list of player rows (with ``slot``)."""
    players = data['fantasy_content']['team'][1]['roster']['0']['players']
    return [parse_player(p) for p in collection(players, 'player')]


def league_teams(data: dict) -> list[dict]:
    """Parse ``/league/{key}/teams`` → flat team property dicts."""
    teams = data['fantasy_content']['league'][1]['teams']
    return [flat(t[0]) for t in collection(teams, 'team')]


def my_team(teams: list[dict]) -> dict | None:
    """The team owned by the logged-in user, if any."""
    return next((t for t in teams if t.get('is_owned_by_current_login') in (1, '1')), None)


def slot_labels(slots: list[str]) -> list[str]:
    """Suffix duplicate slots ``_1, _2 ...`` (``['OF', 'OF', 'C']`` → ``['OF_1', 'OF_2', 'C']``)."""
    totals = {s: slots.count(s) for s in slots}
    seen: dict[str, int] = {}
    out = []
    for s in slots:
        seen[s] = seen.get(s, 0) + 1
        out.append(f'{s}_{seen[s]}' if totals[s] > 1 else s)
    return out


def slot_sort_key(slot: str) -> tuple[int, str]:
    """Sort key putting slots in lineup order (unknown slots last, alphabetically)."""
    return (SLOT_ORDER.index(slot) if slot in SLOT_ORDER else len(SLOT_ORDER), slot)


def slot_label_key(label: str) -> tuple[int, str, int]:
    """Sort key for :func:`slot_labels` output (``'OF_2'`` sorts after ``'OF_1'``, before ``'SP'``)."""
    base, _, n = label.rpartition('_')
    if not (base and n.isdigit()):
        base, n = label, '0'
    return (*slot_sort_key(base), int(n))


# ── League settings / standings / matchups ────────────────────────────────────

def roster_positions(settings_data: dict) -> dict[str, int]:
    """Parse ``/league/{key}/settings`` → ``{slot: count}`` of configured roster slots."""
    settings = flat(settings_data['fantasy_content']['league'][1]['settings'])
    out: dict[str, int] = {}
    for entry in settings.get('roster_positions', []):
        rp = entry.get('roster_position', {}) if isinstance(entry, dict) else {}
        if rp.get('position'):
            out[rp['position']] = out.get(rp['position'], 0) + to_int(rp.get('count'))
    return out


def stat_categories(settings_data: dict) -> dict[str, dict]:
    """Parse ``/league/{key}/settings`` → ``{stat_id: {name, sort_order}}`` (sort_order 1 = higher wins)."""
    settings = flat(settings_data['fantasy_content']['league'][1]['settings'])
    out: dict[str, dict] = {}
    for s in settings.get('stat_categories', {}).get('stats', []):
        st = s.get('stat', {}) if isinstance(s, dict) else {}
        sid = str(st.get('stat_id', ''))
        if sid:
            out[sid] = {'name': st.get('display_name') or st.get('name', sid),
                        'sort_order': to_int(st.get('sort_order'), 1)}
    return out


def empty_slots(expected: dict[str, int], filled: dict[str, int]) -> list[dict]:
    """Active slots with fewer players than configured: ``[{slot, filled, expected, empty_count}]``."""
    out = []
    for slot, exp in expected.items():
        n = filled.get(slot, 0)
        if slot not in IL_SLOTS and n < exp:
            out.append({'slot': slot, 'filled': n, 'expected': exp, 'empty_count': exp - n})
    return out


def parse_stat_value(v: Any) -> float | None:
    """Parse a Yahoo stat value; ``'H/AB'`` strings such as ``'4/32'`` become a ratio."""
    s = str(v).strip()
    try:
        if '/' in s:
            num, den = s.split('/', 1)
            return float(num) / float(den) if float(den) else 0.0
        return float(s)
    except ValueError:
        return None


def compare_stat(mine: Any, theirs: Any, sort_order: int) -> str | None:
    """``'me'`` / ``'them'`` / ``'tie'`` for one category, or None if unparseable."""
    a, b = parse_stat_value(mine), parse_stat_value(theirs)
    if a is None or b is None:
        return None
    if a == b:
        return 'tie'
    return 'me' if (a > b) == (sort_order == 1) else 'them'


def parse_matchup(matchup: dict, team_key: str, categories: dict[str, dict]) -> dict:
    """Summarize one scoreboard matchup from ``team_key``'s point of view.

    Returns: opponent, start, end, status, my_points, opp_points,
    stats: [{stat_id, name, sort_order, mine, theirs, winning}].
    """
    sides: dict[bool, dict] = {}
    for team in collection(matchup['0']['teams'], 'team'):
        info = flat(team[0])
        pts = sub(team, 'team_points', {})
        total = pts.get('total') if isinstance(pts, dict) else None
        stats = sub(team, 'team_stats', {}).get('stats', [])
        sides[info.get('team_key') == team_key] = {
            'name': player_name(info.get('name', '')),
            'points': None if total is None else str(total),
            'stats': {str(s['stat']['stat_id']): str(s['stat'].get('value', ''))
                      for s in stats if isinstance(s.get('stat'), dict)},
        }
    me, opp = sides.get(True, {}), sides.get(False, {})
    stat_rows = []
    for sid, meta in categories.items():
        mine, theirs = me.get('stats', {}).get(sid, ''), opp.get('stats', {}).get(sid, '')
        stat_rows.append({'stat_id': sid, **meta, 'mine': mine, 'theirs': theirs,
                          'winning': compare_stat(mine, theirs, meta['sort_order'])})
    return {
        'opponent': opp.get('name', ''),
        'start': matchup.get('week_start', ''),
        'end': matchup.get('week_end', ''),
        'status': matchup.get('status', ''),
        'my_points': me.get('points'),
        'opp_points': opp.get('points'),
        'stats': stat_rows,
    }


def find_matchup(scoreboard_data: dict, team_key: str) -> tuple[Any, dict | None]:
    """Return ``(week, matchup)`` for ``team_key`` from ``/league/{key}/scoreboard``."""
    sb = scoreboard_data['fantasy_content']['league'][1]['scoreboard']
    for m in collection(sb.get('0', {}).get('matchups', {}), 'matchup'):
        if any(flat(t[0]).get('team_key') == team_key for t in collection(m['0']['teams'], 'team')):
            return sb.get('week'), m
    return sb.get('week'), None


def parse_transactions(data: dict) -> list[dict]:
    """Parse ``/league/{key}/transactions`` → [{type, status, team_name, date, faab_bid,
    waiver_priority, adds: [{name, team, positions}], drops: [...]}]."""
    out = []
    for t in collection(data['fantasy_content']['league'][1]['transactions'], 'transaction'):
        meta = flat(t[0])
        moves: dict[str, list] = {'add': [], 'drop': []}
        for p in collection(sub(t, 'players', {}), 'player'):
            kind = flat(sub(p, 'transaction_data', {})).get('type')
            if kind in moves:
                row = parse_player(p)
                moves[kind].append({k: row[k] for k in ('name', 'team', 'positions', 'player_key')})
        out.append({
            'transaction_key': meta.get('transaction_key', ''),
            'type': meta.get('type', ''),
            'status': meta.get('status', ''),
            'team_name': meta.get('waiver_team_name') or meta.get('trader_team_name', ''),
            'date': meta.get('waiver_date') or meta.get('trade_note_time') or meta.get('timestamp', ''),
            'faab_bid': meta.get('faab_bid'),
            'waiver_priority': meta.get('waiver_priority'),
            'adds': moves['add'],
            'drops': moves['drop'],
        })
    return out


# ── XML payloads ──────────────────────────────────────────────────────────────

def _xml(body: list[str]) -> str:
    return '\n'.join(['<?xml version="1.0"?>', '<fantasy_content>', *body, '</fantasy_content>'])


def lineup_xml(moves: list[tuple[str, str]], for_date: str) -> str:
    """PUT ``/team/{key}/roster`` body. Root is ``<roster>``; slots go in ``<position>``."""
    players = [f'      <player><player_key>{key}</player_key><position>{pos}</position></player>'
               for key, pos in moves]
    return _xml(['  <roster>', '    <coverage_type>date</coverage_type>', f'    <date>{for_date}</date>',
                 '    <players>', *players, '    </players>', '  </roster>'])


def trade_xml(trader_key: str, tradee_key: str, give: list[str], receive: list[str]) -> str:
    """POST ``/league/{key}/transactions`` body proposing a trade."""
    def block(player_key: str, src: str, dst: str) -> str:
        return (f'      <player><player_key>{player_key}</player_key><transaction_data>'
                f'<type>pending_trade</type><source_team_key>{src}</source_team_key>'
                f'<destination_team_key>{dst}</destination_team_key></transaction_data></player>')

    players = [block(k, trader_key, tradee_key) for k in give]
    players += [block(k, tradee_key, trader_key) for k in receive]
    return _xml(['  <transaction>', '    <type>pending_trade</type>',
                 f'    <trader_team_key>{trader_key}</trader_team_key>',
                 f'    <tradee_team_key>{tradee_key}</tradee_team_key>',
                 '    <players>', *players, '    </players>', '  </transaction>'])
