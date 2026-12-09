"""Player profiles: ids, bio, career FanGraphs lines, Statcast seasons and current projections."""
import pandas as pd

from bball.data import BaseballData
from bball.retrievers import savant

CAREER_BATTING = ['G', 'PA', 'AB', 'H', '1B', '2B', '3B', 'HR', 'R', 'RBI', 'SB', 'BB', 'SO', 'HBP', 'SF',
                  'Offense', 'Defense', 'Batting', 'BaseRunning', 'Fielding', 'Positional', 'Replacement',
                  'wLeague', 'RAR', 'WAR']
CAREER_PITCHING = ['G', 'GS', 'IP', 'W', 'L', 'SV', 'SO', 'BB', 'H', 'ER', 'WAR']


def _for_player(df: pd.DataFrame, mlbam_id: int | None) -> pd.DataFrame:
    return df[df['mlbam_id'].eq(mlbam_id).fillna(False)] if mlbam_id and not df.empty else df.iloc[0:0]


def career_totals(rows: pd.DataFrame, columns: list[str]) -> dict:
    """Sum counting stats over season rows (only columns present)."""
    if rows.empty:
        return {}
    totals = rows[[c for c in columns if c in rows.columns]].sum(min_count=1).round(1).to_dict()
    if 'IP' in totals:  # FanGraphs IP notation: .1/.2 are thirds, so sum outs instead
        outs = int((rows['IP'] // 1 * 3 + (rows['IP'] % 1 * 10).round()).sum())
        totals['IP'] = outs // 3 + outs % 3 / 10
    return {'seasons': int(rows['Season'].nunique()), **totals}


def profile(query: str | int, data: BaseballData | None = None, projection_system: str = 'steamer') -> dict:
    """Everything known about one player.

    Extends ``BaseballData.player`` with ``statcast_batting`` / ``statcast_pitching`` seasons
    (2015+), ``career`` totals and current ``projections`` (``bat`` / ``pit`` rows, possibly empty).
    """
    data = data or BaseballData()
    player = data.player(query)
    mlbam_id = player['ids']['mlbam_id']
    played = pd.concat([player['batting'].get('Season', pd.Series()), player['pitching'].get('Season', pd.Series())])
    statcast_seasons = sorted({int(s) for s in played if s >= savant.FIRST_SEASON})
    return {
        **player,
        'career': {
            'batting': career_totals(player['batting'], CAREER_BATTING),
            'pitching': career_totals(player['pitching'], CAREER_PITCHING),
        },
        'statcast_batting': _for_player(data.statcast_batting(statcast_seasons), mlbam_id),
        'statcast_pitching': _for_player(data.statcast_pitching(statcast_seasons), mlbam_id),
        'projections': {kind: _for_player(data.projections(kind, projection_system), mlbam_id)
                        for kind in ('bat', 'pit')},
    }
