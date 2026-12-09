"""Temporal, similarity-based classifiers for next-season WAR changes.

A standardized, distance-weighted k-nearest-neighbor classifier. Fit preprocessing
only on historical training rows; never use target-season outcomes as features.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Study:
    title: str
    definition: str


STUDIES = {
    'breakout': Study('Breakout Candidates', 'Start below 3 WAR, then gain at least 2 WAR and finish at 3+ WAR next season.'),
    'regression': Study('Regression Risk', 'Start at 3+ WAR, then lose at least 2 WAR next season.'),
}
FEATURES = {
    'bat': ['Age', 'PA', 'WAR', 'wRC+', 'ISO', 'BABIP', 'BB%', 'K%', 'AVG', 'OBP', 'SLG', 'SB_per_600'],
    'pit': ['Age', 'IP', 'WAR', 'ERA', 'FIP', 'K/9', 'BB/9', 'HR/9', 'BABIP', 'LOB%', 'GB%', 'WHIP'],
}
MIN_WORKLOAD = {'bat': ('PA', 200), 'pit': ('IP', 50)}
MIN_TRAINING = 30


def prepare_history(frames: dict[int, pd.DataFrame], kind: str) -> pd.DataFrame:
    """One aggregate player-season per ID. 2020 is excluded because of its short schedule."""
    parts = []
    for season, frame in sorted(frames.items()):
        if season == 2020 or frame.empty or not {'IDfg', 'WAR'} <= set(frame):
            continue
        part = frame.copy()
        part['Season'] = season
        if kind == 'bat':
            part['SB_per_600'] = pd.to_numeric(part.get('SB', pd.Series(index=part.index, dtype=float)), errors='coerce') / pd.to_numeric(part.get('PA', pd.Series(index=part.index, dtype=float)), errors='coerce').replace(0, np.nan) * 600
        for key in ['IDfg', *FEATURES[kind]]:
            part[key] = pd.to_numeric(part.get(key, pd.Series(index=part.index, dtype=float)), errors='coerce').replace([np.inf, -np.inf], np.nan)
        # FanGraphs seasonal feed is aggregated across teams; retain largest workload if duplicated.
        workload, minimum = MIN_WORKLOAD[kind]
        part = part.sort_values(workload, ascending=False).drop_duplicates('IDfg')
        part = part.dropna(subset=['IDfg', 'WAR'])
        part['_feature_count'] = part[FEATURES[kind]].notna().sum(axis=1)
        part = part[part[workload] >= minimum]
        parts.append(part.reindex(columns=list(dict.fromkeys(['IDfg', 'Name', 'Team', 'Season', '_feature_count', *FEATURES[kind]]))))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['IDfg', 'Name', 'Team', 'Season', '_feature_count', *FEATURES[kind]])


def eligible(history: pd.DataFrame, study: str) -> pd.DataFrame:
    history = history[history._feature_count >= 8]
    return history[history.WAR < 3] if study == 'breakout' else history[history.WAR >= 3]


def training_pairs(history: pd.DataFrame, study: str, outcome_cutoff: int) -> pd.DataFrame:
    next_year = history[['IDfg', 'Season', 'WAR']].rename(columns={'WAR': 'next_WAR'})
    next_year['outcome_season'] = next_year.Season
    next_year['Season'] -= 1
    pairs = eligible(history, study).merge(next_year, on=['IDfg', 'Season'], how='inner', validate='one_to_one')
    pairs = pairs[pairs.outcome_season <= outcome_cutoff].copy()
    pairs['change'] = pairs.next_WAR - pairs.WAR
    pairs['event'] = ((pairs.change >= 2) & (pairs.next_WAR >= 3)) if study == 'breakout' else pairs.change <= -2
    return pairs.reset_index(drop=True)


class SimilarityModel:
    def __init__(self, training: pd.DataFrame, kind: str, neighbors: int):
        self.training = training.reset_index(drop=True)
        self.features = [key for key in FEATURES[kind] if training[key].notna().any()]
        values = training[self.features].to_numpy(dtype=float)
        self.medians = np.nanmedian(values, axis=0)
        values = np.where(np.isnan(values), self.medians, values)
        self.means = values.mean(axis=0)
        self.scales = values.std(axis=0)
        self.scales[self.scales < 1e-8] = 1
        self.x = (values - self.means) / self.scales
        self.neighbors = neighbors

    def predict(self, row: pd.Series) -> dict | None:
        values = row[self.features].to_numpy(dtype=float)
        values = np.where(np.isnan(values), self.medians, values)
        scaled = (values - self.means) / self.scales
        distances = np.sqrt(np.mean((self.x - scaled) ** 2, axis=1))
        # Similarities must be to OTHER players; exclude every prior season of this player.
        distances[self.training.IDfg.eq(row.IDfg).to_numpy()] = np.inf
        indices = np.argsort(distances, kind='stable')
        indices = indices[np.isfinite(distances[indices])][:self.neighbors]
        if len(indices) < 5:
            return None
        analogs = self.training.iloc[indices]
        weights = 1 / (1 + distances[indices])
        score = float(np.average(analogs.event.astype(float), weights=weights))
        details = []
        for index in indices[:5]:
            analog = self.training.iloc[index]
            differences = np.abs(self.x[index] - scaled)
            closest = [self.features[i] for i in np.argsort(differences)[:3]]
            details.append({'IDfg': int(analog.IDfg), 'Name': analog.Name, 'Season': int(analog.Season),
                            'WAR': float(analog.WAR), 'next_WAR': float(analog.next_WAR),
                            'change': float(analog.change), 'event': bool(analog.event),
                            'distance': float(distances[index]), 'closest_features': closest})
        return {'score': score, 'neighbors': len(indices), 'events': int(analogs.event.sum()),
                'mean_change': float(np.average(analogs.change, weights=weights)),
                'mean_distance': float(distances[indices].mean()),
                'imputed_features': [key for key in self.features if pd.isna(row[key])], 'analogs': details}


def validate(history: pd.DataFrame, study: str, kind: str, cutoff: int, neighbors: int) -> list[dict]:
    """Walk forward through the last three eligible outcome years, never random-split."""
    pairs = training_pairs(history, study, cutoff)
    folds = []
    for outcome_year in sorted(pairs.outcome_season.unique())[-3:]:
        base_year = int(outcome_year) - 1
        train = pairs[pairs.outcome_season <= base_year]
        test = pairs[pairs.outcome_season == outcome_year]
        if len(train) < MIN_TRAINING or test.empty:
            continue
        model = SimilarityModel(train, kind, neighbors)
        predictions = [(row, model.predict(row)) for _, row in test.iterrows()]
        predictions = [(row, result) for row, result in predictions if result is not None]
        if not predictions:
            continue
        y = np.array([float(row.event) for row, _ in predictions])
        scores = np.array([result['score'] for _, result in predictions])
        base_rate = float(train.event.mean())
        top = np.argsort(-scores, kind='stable')[:min(20, len(scores))]
        folds.append({'outcome_season': int(outcome_year), 'training_samples': len(train),
                      'training_outcome_through': int(train.outcome_season.max()), 'samples': len(y),
                      'event_rate': float(y.mean()), 'brier': float(np.mean((scores - y) ** 2)),
                      'baseline_brier': float(np.mean((base_rate - y) ** 2)),
                      'top_count': len(top), 'top_event_rate': float(y[top].mean())})
    return folds


def run_study(frames: dict[int, pd.DataFrame], study: str, kind: str, base_season: int,
              completed_through: int, neighbors: int = 30) -> dict:
    # Future rows cannot influence preparation, preprocessing, eligibility, or validation.
    history = prepare_history({year: frame for year, frame in frames.items() if year <= base_season}, kind)
    cutoff = min(base_season, completed_through)
    training = training_pairs(history, study, cutoff)
    candidates = eligible(history[history.Season == base_season], study)
    workload, minimum = MIN_WORKLOAD[kind]
    result = {'study': study, 'kind': kind, 'base_season': base_season, 'target_season': base_season + 1,
              'definition': STUDIES[study].definition, 'model': 'Standardized distance-weighted k-nearest neighbors',
              'neighbors_requested': neighbors, 'features': FEATURES[kind], 'training_samples': len(training),
              'training_events': int(training.event.sum()), 'base_rate': float(training.event.mean()) if len(training) else None,
              'training_outcome_through': int(training.outcome_season.max()) if len(training) else None,
              'available_seasons': sorted(frames, reverse=True), 'workload': workload, 'minimum_workload': minimum,
              'candidate_count': len(candidates), 'rows': [], 'validation': [], 'status': 'ready',
              'provisional': base_season > completed_through,
              'limitations': ['Conditional on at least '+str(minimum)+' '+workload+' in both seasons; injuries, retirement and lost playing time below this threshold are not modeled.',
                             '2020 and transitions into or out of 2020 are excluded.',
                             'Similarity scores are uncalibrated estimates, not guaranteed outcomes. Historical success does not establish predictive accuracy.',
                             'Current stored historical stats may include later source corrections; this is not an archived point-in-time backtest.']}
    if len(training) < MIN_TRAINING:
        result['status'] = 'insufficient_history'
        return result
    model = SimilarityModel(training, kind, neighbors)
    result['features'] = model.features
    for _, row in candidates.iterrows():
        prediction = model.predict(row)
        if prediction is not None:
            result['rows'].append({'IDfg': int(row.IDfg), 'Name': row.Name, 'Team': row.Team,
                                   'Age': None if pd.isna(row.Age) else float(row.Age), 'WAR': float(row.WAR),
                                   workload: float(row[workload]), **prediction})
    result['rows'].sort(key=lambda row: (-row['score'], row['IDfg']))
    result['validation'] = validate(history, study, kind, cutoff, neighbors)
    return result
