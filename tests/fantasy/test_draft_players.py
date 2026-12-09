import pandas as pd
import pytest

from bball.fantasy import draft, players
from bball.fantasy.names import is_pitcher, norm_name, player_role


@pytest.mark.parametrize('raw, key', [
    ('Shohei Ohtani (Batter)', 'shohei ohtani'),
    ('Shohei Ohtani (Pitcher)', 'shohei ohtani'),
    ('José Ramírez', 'jose ramirez'),
    ('Bobby Witt Jr.', 'bobby witt'),
    ('J.T. Realmuto', 'jt realmuto'),
    ('Ronald Acuña Jr', 'ronald acuna'),
    ('  Aaron   Judge ', 'aaron judge'),
])
def test_norm_name(raw, key):
    assert norm_name(raw) == key


def test_positions():
    assert is_pitcher('SP,RP') and not is_pitcher('1B,Util')
    assert [player_role(p) for p in ('SP,RP', 'RP', 'P', 'OF')] == ['sp', 'rp', 'rp', 'batter']


def adp() -> pd.DataFrame:
    df = pd.DataFrame({
        'name': ['Aaron Judge', 'Shohei Ohtani (Batter)', 'Tarik Skubal', 'Shohei Ohtani (Pitcher)', 'Nobody'],
        'team': ['NYY', 'LAD', 'DET', 'LAD', 'FA'],
        'positions': ['OF', 'Util', 'SP', 'SP', 'C'],
        'adp': [1.2, 1.9, 6.0, 80.0, 300.0],
    })
    df.index = pd.RangeIndex(1, 6, name='rank')
    return df


def rankings() -> pd.DataFrame:
    df = pd.DataFrame({
        'Name': ['Tarik Skubal', 'Aaron Judge', 'Shohei Ohtani', 'Shohei Ohtani'],
        'fantasy_score': [14.0, 13.0, 12.0, 4.0],
        'player_type': ['pitcher', 'batter', 'batter', 'pitcher'],
    })
    df.index = pd.RangeIndex(1, 5, name='rank')
    return df


def test_draft_value_matches_ohtani_by_type():
    v = draft.draft_value(adp(), rankings())
    assert list(v.columns) == draft.VALUE_COLUMNS
    assert len(v) == 4  # 'Nobody' unmatched, no Ohtani cross-product
    row = v.set_index('name').loc['Tarik Skubal']
    assert (row['adp_rank'], row['fantasy_rank'], row['value']) == (3, 1, 2)
    ohtani_p = v.set_index('name').loc['Shohei Ohtani (Pitcher)']
    assert ohtani_p['fantasy_rank'] == 4 and ohtani_p['player_type'] == 'pitcher'
    assert v['value'].is_monotonic_decreasing and v.index[0] == 1


def proj() -> pd.DataFrame:
    return pd.DataFrame({
        'Name': ['Speedy', 'Slugger', 'Both', 'Contact'],
        'Team': ['A', 'B', 'C', 'D'],
        'HR': [5, 40, 32, 10], 'SB': [50, 2, 31, 5], 'AVG': [0.270, 0.250, 0.280, 0.310],
        'R': [80, 90, 100, 70], 'RBI': [40, 110, 95, 60], 'PA': [600] * 4, 'G': [150] * 4,
    })


def test_power_speed_and_average_targets():
    assert draft.power_speed_targets(proj(), 20, 20)['Name'].tolist() == ['Both']
    assert draft.power_speed_targets(proj(), 30, 30)['Name'].tolist() == ['Both']
    assert draft.average_targets(proj(), 0.275)['Name'].tolist() == ['Contact', 'Both']


def test_match_rows_exact_then_prefix():
    df = players.with_norm(pd.DataFrame({'Name': ['Bobby Witt Jr.', 'Juan Soto']}))
    assert players.match_rows(df, 'Bobby Witt')['Name'].tolist() == ['Bobby Witt Jr.']
    assert players.match_rows(df, 'Juan Soto (Batter)')['Name'].tolist() == ['Juan Soto']
    assert players.match_rows(df, 'Nobody Here').empty


def test_clean_and_composite():
    assert players.clean(float('nan')) is None and players.clean('x') is None
    assert players.clean(0.123456) == 0.123
    by_system = {'a': {'HR': 30.0, 'SB': None}, 'b': {'HR': 20.0, 'SB': 10.0}}
    comp = players.composite_projection(by_system, ['HR', 'SB', 'AVG'])
    assert comp == {'HR': 25.0, 'SB': 10.0}


def test_stat_lines_aligns_to_names():
    stats = pd.DataFrame({'Name': ['Aaron Judge', 'Juan Soto'], 'HR': [50, 40], 'PA': [700, 690]})
    names = pd.Series(['Juan Soto', 'Missing Guy'], index=[7, 9])
    out = players.stat_lines(names, stats, ['HR', 'AVG'], 'proj_')
    assert list(out.columns) == ['proj_HR'] and list(out.index) == [7, 9]
    assert out.loc[7, 'proj_HR'] == 40 and pd.isna(out.loc[9, 'proj_HR'])


class StubData:
    def projections(self, kind, system):
        if kind == 'bat':
            return pd.DataFrame({'Name': ['Juan Soto'], 'HR': [35.0], 'AVG': [0.2851]})
        return pd.DataFrame({'Name': ['Tarik Skubal'], 'ERA': [2.9], 'IP': [190.0]})

    def batting(self, seasons):
        return pd.DataFrame({'Name': ['Juan Soto', 'Juan Soto', 'Juan Sotomayor'], 'IDfg': [1, 1, 2],
                             'Season': [2024, 2025, 2025], 'HR': [41, 43, 2]})


def test_attach_projections():
    avail = pd.DataFrame({'name': ['Juan Soto', 'Tarik Skubal', 'Unknown'], 'is_pitcher': [False, True, False]})
    out = players.attach_projections(avail, data=StubData())
    assert out[0]['projections']['HR'] == 35.0 and out[0]['projections']['AVG'] == 0.285
    assert out[1]['projections']['ERA'] == 2.9
    assert out[2]['projections'] == {}


def test_stat_history_by_fg_id():
    fg_id, hist = players.stat_history('Juan Soto', False, 2025, StubData())
    assert fg_id == 1 and [h['season'] for h in hist] == [2025, 2024]
    assert hist[0]['stats']['HR'] == 43.0
