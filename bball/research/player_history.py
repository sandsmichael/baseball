"""Identify prospects conservatively and cache their MLB/MiLB playing history."""
from datetime import timedelta
from functools import partial
from hashlib import sha256

import pandas as pd

from bball.data import normalize_name
from bball.research.pipeline import birth_date, mlbam_id
from bball.retrievers import mlb, player_history


def resolve_prospect(data, player):
    known = mlbam_id(player, data.store)
    if known:
        return known
    name = str(player.get('Name') or '')
    if not name:
        return None
    key = sha256(normalize_name(name).encode()).hexdigest()[:24]
    def search():
        return pd.DataFrame([{'mlbam_id': person['id'], 'Name': person.get('fullName'),
                              'birth_date': person.get('birthDate')}
                             for person in mlb.get('people/search', names=name).get('people', [])])
    people = data._cached('mlb', 'history_identity', key, search,
                          final_after=None, max_age=timedelta(days=7))
    if people.empty:
        return None
    matches = people.loc[people.Name.map(normalize_name) == normalize_name(name)]
    dob = birth_date(player.get('birth_date'))
    if dob:
        matches = matches.loc[matches.birth_date == dob]
    return int(matches.iloc[0].mlbam_id) if len(matches) == 1 else None


def history(data, player_id):
    return data._cached('mlb', 'player_history', f'{player_id}_v1', partial(player_history.history, player_id),
                        final_after=None, max_age=timedelta(hours=12))
