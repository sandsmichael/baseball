import pandas as pd

from bball.retrievers import coerce_numeric, fangraphs, nullable_id, savant


def _fg_row(**kw):
    row = {
        'Name': '<a href="statss.aspx?playerid=15640">Aaron Judge</a>', 'Team': '<a href="x">NYY</a>',
        'PlayerName': 'Aaron Judge', 'TeamNameAbb': 'NYY', 'playerid': 15640, 'xMLBAMID': 592450,
        'Season': 2024, 'HR': 58, 'wRC+': 218, 'Bats': 'R', 'Pace': None,
    }
    return {**row, **kw}


def test_fangraphs_players():
    df = fangraphs.normalize_players(pd.DataFrame([_fg_row(), _fg_row(playerid=1, xMLBAMID=None)]))
    assert list(df.columns[:5]) == ['IDfg', 'mlbam_id', 'Name', 'Team', 'Season']
    assert df.loc[0, 'Name'] == 'Aaron Judge' and df.loc[0, 'Team'] == 'NYY'
    assert df['IDfg'].dtype == 'int64' and str(df['mlbam_id'].dtype) == 'Int64'
    assert pd.isna(df.loc[1, 'mlbam_id'])
    assert {'HR', 'wRC+', 'Bats'} <= set(df.columns)
    assert not {'PlayerName', 'TeamNameAbb', 'playerid', 'xMLBAMID'} & set(df.columns)
    assert pd.api.types.is_numeric_dtype(df['Pace'])


def test_fangraphs_teams():
    raw = pd.DataFrame([_fg_row(teamid=9, TeamName='NYY')])
    df = fangraphs.normalize_teams(raw)
    assert list(df.columns[:3]) == ['Team', 'teamid', 'Season']
    assert df.loc[0, 'Team'] == 'NYY' and 'Name' not in df.columns


def test_savant_normalize():
    raw = pd.DataFrame({'last_name, first_name': ['Judge, Aaron', 'Ohtani, Shohei'], 'player_id': [592450, 660271],
                        'year': [2024, 2024], 'avg_hit_speed': [96.2, 95.8]})
    df = savant.normalize(raw, 2024)
    assert list(df.columns) == ['mlbam_id', 'Name', 'Season', 'avg_hit_speed']
    assert df['Name'].tolist() == ['Aaron Judge', 'Shohei Ohtani']


def test_helpers():
    assert nullable_id(pd.Series(['12', None, '-1', 0, 'sa123'])).tolist()[0] == 12
    assert nullable_id(pd.Series(['12', None, '-1', 0, 'sa123'])).isna().sum() == 4
    df = coerce_numeric(pd.DataFrame({'a': pd.Series(['1', '2'], dtype=object), 'b': pd.Series(['x', 1], dtype=object)}))
    assert pd.api.types.is_numeric_dtype(df['a']) and df['b'].dtype == object


def test_projection_page_season_matches_provider_snapshot():
    import json
    page = {'props': {'pageProps': {'dehydratedState': {'queries': [
        {'queryKey': ['/projections', {'type': 'steamer', 'stats': 'bat'}, False],
         'state': {'data': [{'PlayerName': 'Test', 'HR': 30}]}},
    ]}}}}
    html = ('<nav>2026 Season</nav><title data-next-head="">2027 Projections - Steamer | FanGraphs Baseball</title>'
            '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(page) + '</script>')
    rows, season = fangraphs.projection_page_snapshot(html, 'bat', 'steamer')
    assert season == 2027 and rows[0]['HR'] == 30
    assert fangraphs.projection_page_snapshot(html, 'bat', 'atc') is None
    assert fangraphs.projection_page_snapshot(html, 'pit', 'steamer') is None
    assert fangraphs.projection_page_snapshot('<nav>2026 Projections</nav>', 'bat', 'steamer') is None
