"""Yahoo parsing, auth helpers and client/league logic against synthetic API payloads."""

import base64
import hashlib
import json
import time
import xml.etree.ElementTree as ET

import pandas as pd
import pytest

from bball.fantasy.yahoo import auth, leagues
from bball.fantasy.yahoo import parsing as yp
from bball.fantasy.yahoo.client import Yahoo

# ── Synthetic Yahoo payloads (double-array format) ────────────────────────────


def player(key, name, team='NYY', pos='OF', status='', slot=None, eligible=('OF', 'Util'),
           pct=None, starting=None, extra=None):
    props = [{'player_key': key}, {'name': {'full': name, 'first': name.split()[0]}},
             {'editorial_team_abbr': team}, {'display_position': pos},
             {'eligible_positions': [{'position': p} for p in eligible]}, []]
    if status:
        props.append({'status': status})
    subs = {}
    if slot is not None:
        subs['selected_position'] = [{'coverage_type': 'date'}, {'position': slot}]
    if pct is not None:
        subs['percent_owned'] = [{'coverage_type': 'week'}, {'value': pct}]
    if starting is not None:
        subs['starting_status'] = [{'coverage_type': 'date'}, {'is_starting': starting}]
    subs.update(extra or {})
    return [props, subs] if subs else [props]


def coll(key, items):
    return {'count': len(items), **{str(i): {key: it} for i, it in enumerate(items)}}


def roster_payload(players):
    return {'fantasy_content': {'team': [[{'team_key': 't'}], {'roster': {'0': {'players': coll('player', players)}}}]}}


def league_payload(name, obj):
    return {'fantasy_content': {'league': [[{'league_key': 'l'}], {name: obj}]}}


TEAMS = league_payload('teams', coll('team', [
    [[{'team_key': '458.l.1.t.1'}, {'name': 'Rival'}]],
    [[{'team_key': '458.l.1.t.2'}, {'name': 'Mine'}, {'is_owned_by_current_login': 1}]],
]))

ROSTER = [
    player('p.1', 'Aaron Judge', slot='OF', status='DTD'),
    player('p.2', 'Mike Trout', slot='BN', status='IL10'),
    player('p.3', 'Gerrit Cole', pos='SP', slot='IL', eligible=('SP', 'P')),
    player('p.4', 'Juan Soto', slot='Util', starting=0),
    player('p.5', 'Tarik Skubal', pos='SP', slot='SP', eligible=('SP', 'P'), starting=0),
    player('p.6', 'Paul Skenes', pos='SP', slot='BN', eligible=('SP', 'P'), starting=1),
    player('p.7', 'Emmanuel Clase', pos='RP', slot='BN', eligible=('RP', 'P'), starting=1),
    player('p.8', 'Shohei Ohtani (Pitcher)', pos='SP', slot='IL', status='IL15', eligible=('SP',)),
]


class FakeSession:
    """Routes GET paths to canned payloads and records writes."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, path):
        self.calls.append(('GET', path))
        for prefix, payload in self.routes.items():
            if path.startswith(prefix):
                return payload
        raise KeyError(path)

    def put(self, path, xml):
        self.calls.append(('PUT', path, xml))
        return {}

    post = put

    def game_key(self, season):
        return '458'


def client(extra_routes=None):
    routes = {'/league/458.l.1/teams': TEAMS, '/team/458.l.1.t.2/roster': roster_payload(ROSTER)}
    routes.update(extra_routes or {})
    return Yahoo(league_id=1, season=2026, session=FakeSession(routes))


# ── parsing ───────────────────────────────────────────────────────────────────


def test_flat_and_collection():
    assert yp.flat([{'a': 1}, {'b': 2}, [], 'x']) == {'a': 1, 'b': 2}
    assert yp.flat({'a': 1}) == {'a': 1}
    assert list(yp.collection([], 'player')) == []  # Yahoo returns [] for empty collections
    assert list(yp.collection(coll('team', ['x', 'y']), 'team')) == ['x', 'y']


def test_parse_player_full():
    row = yp.parse_player(player('p.9', 'Juan Soto', pos='OF,Util', status='DTD', slot='BN', pct=87.5, starting=1))
    assert row['name'] == 'Juan Soto' and row['positions'] == 'OF,Util' and row['status'] == 'DTD'
    assert row['slot'] == 'BN' and row['pct_owned'] == 87.5 and row['is_starting'] == '1'
    assert row['eligible_positions'] == ['OF', 'Util']
    assert set(row) == set(yp.PLAYER_ROW_COLUMNS)


def test_parse_player_defaults():
    row = yp.parse_player(player('p.9', 'Nobody'))
    assert row['slot'] == '' and row['pct_owned'] == 0.0 and row['is_starting'] is None and row['status'] == ''


def test_name_and_eligible_variants():
    assert yp.player_name({'first': 'A', 'last': 'B'}) == 'A B'
    assert yp.player_name('Plain') == 'Plain'
    assert yp.eligible_positions({'position': 'C'}) == ['C']
    assert yp.eligible_positions({'position': ['C', '1B']}) == ['C', '1B']
    assert yp.eligible_positions(['SP', {'position': 'P'}]) == ['SP', 'P']


def test_percent_owned_variants():
    assert yp.percent_owned([[], {'percent_owned': {'value': '12'}}]) == 12.0
    assert yp.percent_owned([[], {'percent_owned': 33}]) == 33.0
    assert yp.percent_owned([[]]) == 0.0


def test_my_team():
    assert yp.my_team(yp.league_teams(TEAMS))['team_key'] == '458.l.1.t.2'
    assert yp.my_team([{'team_key': 'x'}]) is None


def test_slot_labels_and_order():
    assert yp.slot_labels(['OF', 'C', 'OF', 'BN']) == ['OF_1', 'C', 'OF_2', 'BN']
    labels = ['BN_1', 'SP', 'OF_2', 'C', 'OF_1', 'XYZ', 'BN_2']
    assert sorted(labels, key=yp.slot_label_key) == ['C', 'OF_1', 'OF_2', 'SP', 'BN_1', 'BN_2', 'XYZ']


def settings_payload():
    return league_payload('settings', [{
        'roster_positions': [{'roster_position': {'position': p, 'count': c}}
                             for p, c in [('C', 1), ('OF', 3), ('BN', 5), ('IL', 2)]],
        'stat_categories': {'stats': [
            {'stat': {'stat_id': 7, 'display_name': 'R', 'sort_order': '1'}},
            {'stat': {'stat_id': 26, 'display_name': 'ERA', 'sort_order': '0'}},
            {'stat': {'stat_id': 3, 'display_name': 'AVG', 'sort_order': '1'}},
        ]},
    }])


def test_settings_parsing_and_empty_slots():
    expected = yp.roster_positions(settings_payload())
    assert expected == {'C': 1, 'OF': 3, 'BN': 5, 'IL': 2}
    empty = yp.empty_slots(expected, {'C': 1, 'OF': 2, 'BN': 5})
    assert empty == [{'slot': 'OF', 'filled': 2, 'expected': 3, 'empty_count': 1}]  # IL never reported
    cats = yp.stat_categories(settings_payload())
    assert cats['26'] == {'name': 'ERA', 'sort_order': 0}


@pytest.mark.parametrize('mine, theirs, order, result', [
    ('10', '8', 1, 'me'), ('3.10', '2.50', 0, 'them'), ('2.50', '2.50', 0, 'tie'),
    ('4/32', '3/30', 1, 'me'), ('-', '5', 1, None), ('0/0', '1/4', 1, 'them'),
])
def test_compare_stat(mine, theirs, order, result):
    assert yp.compare_stat(mine, theirs, order) == result


def scoreboard_payload():
    def team(key, name, pts, stats):
        return [[{'team_key': key}, {'name': name}],
                {'team_points': {'total': pts},
                 'team_stats': {'stats': [{'stat': {'stat_id': k, 'value': v}} for k, v in stats.items()]}}]
    matchup = {'week_start': '2026-04-06', 'week_end': '2026-04-12', 'status': 'midevent',
               '0': {'teams': coll('team', [team('458.l.1.t.1', 'Rival', 4, {7: '30', 26: '3.10', 3: '50/200'}),
                                            team('458.l.1.t.2', 'Mine', 5, {7: '35', 26: '2.90', 3: '40/200'})])}}
    return league_payload('scoreboard', {'week': 2, '0': {'matchups': coll('matchup', [matchup])}})


def test_matchup_parsing():
    week, m = yp.find_matchup(scoreboard_payload(), '458.l.1.t.2')
    assert week == 2
    out = yp.parse_matchup(m, '458.l.1.t.2', yp.stat_categories(settings_payload()))
    assert out['opponent'] == 'Rival' and out['my_points'] == '5' and out['opp_points'] == '4'
    assert {s['name']: s['winning'] for s in out['stats']} == {'R': 'me', 'ERA': 'me', 'AVG': 'them'}
    assert yp.find_matchup(scoreboard_payload(), 'nope')[1] is None


def test_parse_transactions():
    t = [[{'transaction_key': 'x'}, {'type': 'add/drop'}, {'status': 'successful'}, {'faab_bid': '3'}],
         {'players': coll('player', [
             [player('p.1', 'Add Guy')[0], {'transaction_data': [{'type': 'add'}]}],
             [player('p.2', 'Drop Guy')[0], {'transaction_data': {'type': 'drop'}}],
         ])}]
    out = yp.parse_transactions(league_payload('transactions', coll('transaction', [t])))
    assert out[0]['status'] == 'successful' and out[0]['faab_bid'] == '3'
    assert [p['name'] for p in out[0]['adds']] == ['Add Guy']
    assert out[0]['drops'][0]['player_key'] == 'p.2'


def test_lineup_xml_uses_position_under_roster_root():
    root = ET.fromstring(yp.lineup_xml([('k1', 'BN'), ('k2', 'OF')], '2026-04-01'))
    roster = root.find('roster')
    assert roster.findtext('coverage_type') == 'date' and roster.findtext('date') == '2026-04-01'
    assert [(p.findtext('player_key'), p.findtext('position')) for p in roster.iter('player')] == \
        [('k1', 'BN'), ('k2', 'OF')]
    assert root.find('.//selected_position') is None


def test_trade_xml():
    root = ET.fromstring(yp.trade_xml('me', 'them', ['g1'], ['r1', 'r2']))
    tx = root.find('transaction')
    assert tx.findtext('type') == 'pending_trade' and tx.findtext('tradee_team_key') == 'them'
    moves = [(p.findtext('player_key'), p.findtext('transaction_data/source_team_key')) for p in tx.iter('player')]
    assert moves == [('g1', 'me'), ('r1', 'them'), ('r2', 'them')]


# ── auth ──────────────────────────────────────────────────────────────────────


def test_parse_env_formats():
    env = auth.parse_env('Client_ID: "abc123"\nClient_Secret: xyz\nYahoo_Email=me@x.com\n# comment\n')
    assert env == {'Client_ID': 'abc123', 'Client_Secret': 'xyz', 'Yahoo_Email': 'me@x.com'}


def test_pkce_pair():
    verifier, challenge = auth.pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    assert challenge == expected and '=' not in verifier


def test_2fa_detection_excludes_password_page():
    assert auth.is_2fa_page('https://login.yahoo.com/account/challenge/challenge-selector?x=1')
    assert not auth.is_2fa_page('https://login.yahoo.com/account/challenge/password?x=1')


def test_auth_code_from_url():
    assert auth.auth_code_from_url('https://localhost/?code=abc&state=1') == 'abc'
    assert auth.auth_code_from_url('https://login.yahoo.com/?code=abc') is None


def test_creds_repair_and_expiry(tmp_path):
    f = tmp_path / 'creds.json'
    f.write_text(json.dumps({'consumer_key': 'k', 'token_time': time.time()}) + '}}')
    assert auth.load_creds(f)['consumer_key'] == 'k'
    assert json.loads(f.read_text())['consumer_key'] == 'k'  # file rewritten clean
    assert not auth.token_is_expired(f)
    auth.save_creds(f, {'token_time': time.time() - 4000})
    assert auth.token_is_expired(f)
    assert auth.token_is_expired(tmp_path / 'missing.json')
    assert not auth.refresh_tokens(f)  # no refresh token → no HTTP call


# ── client ────────────────────────────────────────────────────────────────────


def test_fetch_resolves_keys():
    yf = client().fetch()
    assert yf.league_key == '458.l.1' and yf.team_key == '458.l.1.t.2' and yf.team_id == '2'


def test_league_key_constructor_skips_game_lookup():
    yf = Yahoo(session=FakeSession({}), league_key='431.l.99')
    assert yf.league_id == '99' and yf.game_key == '431'


def test_roster_and_roster_slot():
    yf = client()
    assert list(yf.roster.columns) == yp.ROSTER_COLUMNS
    assert yf.roster_slot('skenes') == ('p.6', 'BN', ['SP', 'P'])
    with pytest.raises(ValueError):
        yf.roster_slot('Nobody')


def test_players_query_and_ownership():
    payload = league_payload('players', coll('player', [
        player('p.1', 'X', pct=50, extra={'ownership': [{'ownership_type': 'team'}, {'owner_team_name': 'Mine'}]}),
    ]))
    yf = client({'/league/458.l.1/players': payload})
    df = yf.players('W', 'SP', count=10, out='percent_owned')
    path = '/league/458.l.1/players;status=W;position=SP;count=10;sort=AR;out=percent_owned'
    assert yf.session.calls[-1] == ('GET', path)
    assert df.loc[0, 'pct_owned'] == 50
    assert yf.ownership('p.1') == {'ownership_type': 'team', 'owner_team_name': 'Mine', 'pct_owned': 50.0}


def test_empty_player_list_keeps_columns():
    yf = client({'/league/458.l.1/players': league_payload('players', [])})
    assert list(yf.search('zzz').columns) == [*yp.PLAYER_COLUMNS, 'headshot_url']
    assert yf.free_agents(count=5).empty


def test_empty_slots_and_set_lineup():
    yf = client({'/league/458.l.1/settings': settings_payload()})
    assert {s['slot'] for s in yf.empty_slots()} == {'C', 'OF', 'BN'}
    yf.set_lineup([('p.6', 'SP')], '2026-04-01')
    method, path, xml = yf.session.calls[-1]
    assert (method, path) == ('PUT', '/team/458.l.1.t.2/roster') and '<position>SP</position>' in xml


def test_matchup_scores():
    yf = client({'/league/458.l.1/settings': settings_payload(), '/league/458.l.1/scoreboard': scoreboard_payload()})
    m = yf.matchup_scores()
    assert m['week'] == 2 and m['opponent'] == 'Rival' and len(m['stats']) == 3


# ── leagues (pure pieces) ─────────────────────────────────────────────────────


def roster_rows():
    return [yp.parse_player(p) for p in ROSTER]


def test_roster_alert_predicates():
    rows = {r['name']: r for r in roster_rows()}
    assert [n for n, r in rows.items() if leagues.is_il_candidate(r)] == ['Mike Trout']
    assert [n for n, r in rows.items() if leagues.is_dtd_starter(r)] == ['Aaron Judge']
    assert [n for n, r in rows.items() if leagues.is_il_overflow(r)] == ['Gerrit Cole']
    assert [n for n, r in rows.items() if leagues.is_lineup_scratch(r)] == ['Juan Soto']


def test_plan_sp_swaps_only_sp_eligible_bench_starters():
    pairs = leagues.plan_sp_swaps(roster_rows())
    assert [(a['name'], b['name']) for a, b in pairs] == [('Tarik Skubal', 'Paul Skenes')]


def test_find_upgrades_same_role_best_pair():
    available = pd.DataFrame([
        {'league': 'L', 'my_team': 'Mine', 'name': 'Free Bat', 'positions': 'OF', 'pct_owned': 60},
        {'league': 'L', 'my_team': 'Mine', 'name': 'Free Arm', 'positions': 'SP', 'pct_owned': 50},
    ])
    rostered = pd.DataFrame([
        {'league': 'L', 'name': 'Weak Bat', 'positions': '1B', 'slot': '1B'},
        {'league': 'L', 'name': 'Weaker Bat', 'positions': 'OF', 'slot': 'BN'},
        {'league': 'L', 'name': 'Strong Arm', 'positions': 'SP', 'slot': 'SP'},
        {'league': 'L', 'name': 'Closer', 'positions': 'RP', 'slot': 'RP'},
    ])
    curr = {('free bat', 'batter'): 2.0, ('weak bat', 'batter'): 1.0, ('weaker bat', 'batter'): -1.0,
            ('free arm', 'pitcher'): 1.0, ('strong arm', 'pitcher'): 5.0, ('closer', 'pitcher'): -3.0}
    out = leagues.find_upgrades(available, rostered, curr, {})
    assert list(out.columns) == leagues.UPGRADE_COLUMNS
    assert out[['available', 'rostered', 'curr_improvement']].values.tolist() == [['Free Bat', 'Weaker Bat', 3.0]]


def test_score_lookup_separates_two_way_players():
    r = pd.DataFrame({'Name': ['Shohei Ohtani', 'Shohei Ohtani'], 'player_type': ['batter', 'pitcher'],
                      'fantasy_score': [9.0, 3.0]})
    lookup = leagues._score_lookup(r)
    assert lookup[('shohei ohtani', 'batter')] == 9.0 and lookup[('shohei ohtani', 'pitcher')] == 3.0


# ── leagues (end-to-end over a fake session) ──────────────────────────────────

LEAGUES = pd.DataFrame([{'league_id': '1', 'team_name': 'Mine', 'name': 'Test League', 'scoring_method': 'roto',
                         'num_teams': 12, 'draft_status': 'postdraft', 'league_key': '458.l.1'}])

AVAILABLE = league_payload('players', coll('player', [
    player('p.20', 'Free Bat', pct=80), player('p.21', 'Free Arm', pos='SP', pct=60),
    player('p.22', 'Fringe Bat', pct=10),
]))


def fake_session():
    return client({'/league/458.l.1/players': AVAILABLE,
                   '/league/458.l.1/transactions': league_payload('transactions', [])}).session


def test_cross_league_alerts():
    s = fake_session()
    il = leagues.il_candidates(LEAGUES, session=s)
    assert list(il.columns) == leagues.ALERT_COLUMNS
    assert il[['league', 'my_team', 'name', 'mlb_team', 'slot']].values.tolist() == \
        [['Test League', 'Mine', 'Mike Trout', 'NYY', 'BN']]
    assert leagues.lineup_scratches(LEAGUES, session=s)['name'].tolist() == ['Juan Soto']


def test_all_rosters_wide_in_lineup_order():
    wide = leagues.all_rosters(LEAGUES, session=fake_session())
    assert list(wide.columns) == ['Mine']
    assert list(wide.index) == ['OF', 'Util', 'SP', 'BN_1', 'BN_2', 'BN_3', 'IL_1', 'IL_2']


def test_top_available_all_leagues_filters_by_pct_owned():
    df = leagues.top_available_all_leagues(LEAGUES, session=fake_session(), n=3)
    assert list(df.columns) == leagues.AVAILABLE_COLUMNS
    assert df[['type', 'rank', 'name']].values.tolist() == [['batter', 1, 'Free Bat'], ['pitcher', 1, 'Free Arm']]


def test_auto_start_pitchers_swaps(monkeypatch):
    swaps = []
    monkeypatch.setattr(Yahoo, 'swap', lambda self, a, b, d=None: swaps.append((a, b, d)))
    results = leagues.auto_start_pitchers(LEAGUES, session=fake_session(), days=2)
    assert [(r['started'], r['started_from'], r['benched'], r['status']) for r in results] == \
        [('Paul Skenes', 'BN', 'Tarik Skubal', 'ok')] * 2
    assert [s[:2] for s in swaps] == [('Tarik Skubal', 'Paul Skenes')] * 2


def test_upgrade_candidates_with_injected_data():
    class Data:
        def batting(self, season):
            return pd.DataFrame({'Name': ['Free Bat', 'Aaron Judge', 'Juan Soto'], 'PA': [300, 600, 600],
                                 'AB': [270, 540, 540], 'R': [60, 50, 90], 'HR': [20, 10, 30],
                                 'RBI': [60, 40, 90], 'SB': [5, 2, 3], 'AVG': [0.28, 0.22, 0.29]})

        def pitching(self, season):
            return pd.DataFrame({'Name': ['Free Arm', 'Tarik Skubal'], 'IP': [50.0, 180.0], 'W': [3, 14],
                                 'SV': [0, 0], 'SO': [50, 210], 'ERA': [4.5, 2.6], 'WHIP': [1.4, 0.95]})

        def projections(self, kind, system):
            raise LookupError('no projections')

    out = leagues.upgrade_candidates(LEAGUES, session=fake_session(), data=Data())
    assert list(out.columns) == leagues.UPGRADE_COLUMNS
    # Unscored rostered players (Skenes has no stats) always count as beatable; scored pairs sort first.
    assert out[['available', 'rostered']].values.tolist() == [['Free Bat', 'Aaron Judge'], ['Free Arm', 'Paul Skenes']]
    assert out.loc[0, 'curr_improvement'] > 0 and pd.isna(out.loc[0, 'avail_proj_score'])
