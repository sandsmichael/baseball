"""Run expectancy (RE24) and wOBA weights derived from pitch-level Statcast.

Method
------
1. **RE24.** Every half-inning sits in one of 24 base/out states. For each plate appearance,
   ``runs_from_here`` = runs scored in the rest of the half-inning; averaging by state gives
   the run expectancy matrix.
2. **Linear weights.** ``run_value = RE[after] - RE[before] + runs_on_play``, where the
   post-play state is the next PA's pre-play state in the same half-inning (inning-ending
   PAs go to 3 outs / RE 0). Averaging by event gives each event's linear weight.
3. **wOBA scale.** Weights are taken relative to an out (``lw - lw_out``) and multiplied by
   ``lgOBP / lg_raw_woba`` so league wOBA equals league OBP.

Extra innings (ghost runner since 2020), intentional walks, sacrifices and baserunning
events are excluded. Results match FanGraphs within ~0.02 (2024: BB .69, HBP .72, 1B .88,
2B 1.25, 3B 1.59, HR 2.04).

    >>> WobaWeights(2024).summary()
    >>> RunExpectancy(2024).display()
"""
import logging
import warnings

import pandas as pd

from bball.data import BaseballData

log = logging.getLogger(__name__)

# Statcast columns needed (the rest of the ~118 are never loaded into the result).
COLUMNS = [
    'game_pk', 'game_date', 'inning', 'inning_topbot', 'at_bat_number', 'batter', 'events',
    'outs_when_up', 'on_1b', 'on_2b', 'on_3b', 'bat_score', 'post_bat_score',
]

WOBA_EVENTS = ('walk', 'hit_by_pitch', 'single', 'double', 'triple', 'home_run')
HIT_EVENTS = {'single', 'double', 'triple', 'home_run'}
OUT_EVENTS = {
    'strikeout', 'field_out', 'grounded_into_double_play', 'force_out', 'fielders_choice_out',
    'strikeout_double_play', 'other_out', 'double_play', 'triple_play',
}
# Not batter-driven PA outcomes, or selection-biased.
SKIP_EVENTS = {
    'intentional_walk', 'sac_bunt', 'sac_fly', 'sac_bunt_double_play', 'catcher_interf', 'balk',
    'caught_stealing_2b', 'caught_stealing_3b', 'caught_stealing_home', 'pickoff_1b', 'pickoff_2b',
    'pickoff_3b', 'runner_double_play', 'wild_pitch', 'passed_ball', 'fielders_choice',
}

FANGRAPHS_2024 = {'walk': 0.690, 'hit_by_pitch': 0.720, 'single': 0.880, 'double': 1.250,
                  'triple': 1.590, 'home_run': 2.040}

# Base state bitmask: bit 0 = 1B, bit 1 = 2B, bit 2 = 3B.
BASE_LABELS = {0: '---', 1: '1--', 2: '-2-', 3: '12-', 4: '--3', 5: '1-3', 6: '-23', 7: '123'}
HALF_INNING = ['game_pk', 'inning', 'inning_topbot']


def _runners_code(df: pd.DataFrame) -> pd.Series:
    return df['on_1b'].notna().astype(int) + 2 * df['on_2b'].notna().astype(int) + 4 * df['on_3b'].notna().astype(int)


def _re_lookup(matrix: dict, outs: pd.Series, runners: pd.Series) -> pd.Series:
    """RE for each (outs, runners) pair; 0 once the inning is over."""
    keys = pd.MultiIndex.from_arrays([outs, runners])
    return pd.Series(pd.Series(matrix).reindex(keys).fillna(0.0).to_numpy(), index=outs.index)


class RunExpectancy:
    """RE24 matrix for one season, built from Statcast via ``BaseballData.pitches``."""

    def __init__(self, season: int, data: BaseballData | None = None, extra_innings: bool = False):
        self.season = season
        self.data = data or BaseballData()
        self.extra_innings = extra_innings
        self._pa: pd.DataFrame | None = None
        self._matrix: dict | None = None

    @property
    def pa_table(self) -> pd.DataFrame:
        """One row per plate appearance with pre/post base-out state and ``runs_on_play``."""
        if self._pa is None:
            start, end = self.data.season_dates(self.season)
            self._pa = self._build_pa_table(self.data.pitches(start, end, columns=COLUMNS))
        return self._pa

    @property
    def matrix(self) -> dict[tuple[int, int], float]:
        """``{(outs, runners_code): expected runs}``."""
        if self._matrix is None:
            self._matrix = self._compute_re24(self.pa_table)
        return self._matrix

    def display(self) -> pd.DataFrame:
        """RE24 as an 8 (base states) x 3 (outs) table."""
        return pd.DataFrame({
            f'{outs} outs': [round(self.matrix.get((outs, rc), float('nan')), 3) for rc in range(8)]
            for outs in range(3)
        }, index=pd.Index(BASE_LABELS.values(), name='base_state'))

    def _build_pa_table(self, pitches: pd.DataFrame) -> pd.DataFrame:
        if pitches.empty:
            raise RuntimeError(f'no Statcast data for {self.season}')
        pa = pitches[pitches['events'].notna() & (pitches['events'] != '')]
        if not self.extra_innings:
            pa = pa[pa['inning'] <= 9]
        pa = pa.sort_values(HALF_INNING + ['at_bat_number'], ignore_index=True)
        pa['runners_code'] = _runners_code(pa)
        pa['outs'] = pa['outs_when_up'].astype(int)
        pa['runs_on_play'] = (pa['post_bat_score'] - pa['bat_score']).clip(lower=0)

        grp = pa.groupby(HALF_INNING)
        pa['inning_end'] = grp['outs'].shift(-1).isna()
        pa['post_outs'] = grp['outs'].shift(-1).fillna(3).astype(int)
        pa['post_runners_code'] = grp['runners_code'].shift(-1).fillna(0).astype(int)

        # Runs scored from this PA to the end of the half-inning (computed before dropping events).
        grp = pa.groupby(HALF_INNING)['runs_on_play']
        pa['runs_from_here'] = grp.transform('sum') - grp.cumsum() + pa['runs_on_play']

        pa = pa[~pa['events'].isin(SKIP_EVENTS)].reset_index(drop=True)
        log.info('RE24 %s: %d plate appearances', self.season, len(pa))
        return pa

    @staticmethod
    def _compute_re24(pa: pd.DataFrame) -> dict:
        stats = pa.groupby(['outs', 'runners_code'])['runs_from_here'].agg(['mean', 'count'])
        thin = stats[stats['count'] < 30]
        if len(thin):
            warnings.warn(f'RE24: {len(thin)} cells have < 30 observations: {thin.index.tolist()}')
        return stats['mean'].to_dict()


class WobaWeights:
    """wOBA weights for one season, derived from a ``RunExpectancy``."""

    def __init__(self, season: int, re: RunExpectancy | None = None, data: BaseballData | None = None):
        self.season = season
        self.re = re or RunExpectancy(season, data)
        self._linear: dict | None = None
        self._scale: float | None = None

    @property
    def linear_weights(self) -> dict[str, float]:
        """Unscaled run value per event, plus aggregate ``out``."""
        if self._linear is None:
            pa = self.re.pa_table
            run_value = (_re_lookup(self.re.matrix, pa['post_outs'], pa['post_runners_code'])
                         - _re_lookup(self.re.matrix, pa['outs'], pa['runners_code']) + pa['runs_on_play'])
            self._linear = run_value.groupby(pa['events']).mean().to_dict()
            self._linear['out'] = run_value[pa['events'].isin(OUT_EVENTS)].mean()
        return self._linear

    @property
    def scale_factor(self) -> float:
        """``lgOBP / lg_raw_woba``, where raw wOBA uses out-relative linear weights."""
        if self._scale is None:
            counts = self.re.pa_table['events'].value_counts()

            def n(events: set[str]) -> int:
                return int(counts.reindex(list(events), fill_value=0).sum())

            on_base = n(HIT_EVENTS) + n({'walk', 'hit_by_pitch'})
            lw = self.linear_weights
            raw = sum((lw.get(e, lw['out']) - lw['out']) * n({e}) for e in WOBA_EVENTS)
            self._scale = on_base / raw  # lgOBP / lg_raw_woba share the PA denominator
        return self._scale

    @property
    def weights(self) -> dict[str, float]:
        """Scaled wOBA weight per event (relative to an out, so ``out`` is 0)."""
        lw = self.linear_weights
        return {e: (lw[e] - lw['out']) * self.scale_factor for e in (*WOBA_EVENTS, 'out') if e in lw}

    def summary(self) -> pd.DataFrame:
        """event | linear_weight | woba_weight."""
        df = pd.DataFrame({'linear_weight': self.linear_weights, 'woba_weight': self.weights})
        return df.loc[[e for e in (*WOBA_EVENTS, 'out') if e in df.index]].round(4).rename_axis('event')

    def validate(self, expected: dict[str, float] | None = None, tol: float = 0.025) -> pd.DataFrame:
        """Compare against published weights (default FanGraphs 2024); ``ok`` marks |delta| <= ``tol``."""
        expected = expected or FANGRAPHS_2024
        df = pd.DataFrame({'computed': pd.Series(self.weights), 'expected': pd.Series(expected)}).dropna()
        df['delta'] = (df['computed'] - df['expected']).abs()
        df['ok'] = df['delta'] <= tol
        return df.round(3)
