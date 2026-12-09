"""MLB Pipeline's public, server-rendered prospect board snapshots."""
import json
import re
from html.parser import HTMLParser

import pandas as pd

from bball import http

TEAMS = {
    'ARI': (109, 'dbacks'), 'ATL': (144, 'braves'), 'BAL': (110, 'orioles'), 'BOS': (111, 'redsox'),
    'CHC': (112, 'cubs'), 'CHW': (145, 'whitesox'), 'CIN': (113, 'reds'), 'CLE': (114, 'guardians'),
    'COL': (115, 'rockies'), 'DET': (116, 'tigers'), 'HOU': (117, 'astros'), 'KC': (118, 'royals'),
    'LAA': (108, 'angels'), 'LAD': (119, 'dodgers'), 'MIA': (146, 'marlins'), 'MIL': (158, 'brewers'),
    'MIN': (142, 'twins'), 'NYM': (121, 'mets'), 'NYY': (147, 'yankees'), 'ATH': (133, 'athletics'),
    'PHI': (143, 'phillies'), 'PIT': (134, 'pirates'), 'SD': (135, 'padres'), 'SEA': (136, 'mariners'),
    'SF': (137, 'giants'), 'STL': (138, 'cardinals'), 'TB': (139, 'rays'), 'TEX': (140, 'rangers'),
    'TOR': (141, 'bluejays'), 'WSH': (120, 'nationals'),
}
ALIASES = {'OAK': 'ATH', 'CWS': 'CHW', 'KCR': 'KC', 'SDP': 'SD', 'SFG': 'SF', 'TBR': 'TB', 'WSN': 'WSH', 'AZ': 'ARI'}
GRADE_NAMES = ('Hit', 'Power', 'Run', 'Arm', 'Field', 'Fastball', 'Slider', 'Curveball', 'Changeup', 'Splitter', 'Cutter', 'Sweeper', 'Control', 'Overall')


def team_code(value):
    value = str(value or '').upper().strip()
    return ALIASES.get(value, value)


def board_url(season, group='top100'):
    return f'https://www.mlb.com/milb/prospects/{season}/{group}'


class PageState(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.state = None

    def handle_starttag(self, tag, attrs):
        value = dict(attrs).get('data-init-state')
        if value:
            parsed = json.loads(value)
            if str(parsed.get('appName', '')).startswith('prospects'):
                self.state = parsed


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1
        elif tag in ('p', 'div', 'br', 'li'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('p', 'div', 'li'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def report_text(html):
    parser = PlainText()
    parser.feed(html)
    paragraphs = [re.sub(r'\s+', ' ', line).strip() for line in ''.join(parser.parts).split('\n')]
    return '\n\n'.join(line for line in paragraphs if line and not line.lower().startswith('video scouting report'))


def parse_board(html, season, group='top100'):
    parser = PageState()
    parser.feed(html)
    state = parser.state
    if not state or str(state.get('context', {}).get('year')) != str(season) or state['context'].get('list') != group:
        raise ValueError(f'MLB Pipeline has not returned the requested {season} {group} board')
    payload = state.get('payload', {})
    rankings = next((value for key, value in payload.get('ROOT_QUERY', {}).items()
                     if key.startswith('getPlayerRankingsFromSelection(') and f'sel-pr-{season}-{group}"' in key), None)
    if not isinstance(rankings, list):
        raise ValueError('MLB Pipeline ranking data is unavailable')
    rows = []
    for ranked in rankings:
        entity = ranked.get('playerEntity') or {}
        person = payload.get((entity.get('player') or {}).get('__ref'), {})
        if not person.get('id'):
            continue
        # Do not fall back to international/draft or another year's report.
        bios = [bio for bio in (entity.get('prospectBio') or []) if bio.get('contentTitle') == str(season)]
        text = report_text(bios[-1].get('contentText') or '') if bios else ''
        grade_line = next((line for line in text.split('\n\n') if line.lower().startswith('scouting grades')), '')
        grades = {name: int(match[1]) for name in GRADE_NAMES
                  if (match := re.search(rf'\b{re.escape(name)}:\s*(\d{{2}})\b', grade_line)) and 20 <= int(match[1]) <= 80}
        roster = payload.get((person.get('activeRosterMLB') or person.get('activeRoster') or {}).get('__ref'), {})
        org_id = roster.get('parentOrgId') or roster.get('id')
        team = next((code for code, (id_, _) in TEAMS.items() if id_ == org_id), None)
        rows.append({
            'mlbam_id': int(person['id']), 'Name': ' '.join(filter(None, [person.get('useName'), person.get('useLastName')])),
            'birth_date': person.get('birthDate'), 'Team': team, 'Pos': entity.get('position'),
            'Season': season, 'ETA': entity.get('eta'), 'overall_rank': ranked.get('rank') if group == 'top100' else None,
            'org_rank': ranked.get('rank') if group != 'top100' else None,
            'overall_grade': grades.pop('Overall', None), 'grades': grades,
            'scouting_report': '\n\n'.join(line for line in text.split('\n\n') if line != grade_line) or None,
            'source_url': f'{board_url(season, group)}/{person.get("nameSlug") or person["id"]}',
        })
    return pd.DataFrame(rows).drop_duplicates('mlbam_id') if rows else pd.DataFrame()


def board(season, group='top100'):
    if group != 'top100' and group not in {slug for _, slug in TEAMS.values()}:
        raise ValueError('Unknown MLB Pipeline board')
    return parse_board(http.get(board_url(season, group), timeout=30).text, season, group)
