"""Season-specific player graphics from stored FanGraphs measurements."""
import math
import pandas as pd

PITCHES = {
    'FA': ('Four-seam', 'FF'), 'FT': ('Two-seam', None), 'FC': ('Cutter', 'FC'),
    'FS': ('Splitter', 'FS'), 'FO': ('Forkball', 'FO'), 'SI': ('Sinker', 'SI'),
    'SL': ('Slider family', 'SL'), 'CU': ('Curveball family', 'CU'), 'KC': ('Knuckle curve', 'KC'),
    'EP': ('Eephus', None), 'CH': ('Changeup', 'CH'), 'SC': ('Screwball', None),
    'KN': ('Knuckleball', None), 'UN': ('Unclassified', None),
}
SUBTYPES = {'SL': [('SLO', 'Slider'), ('ST', 'Sweeper')], 'CU': [('CUO', 'Curveball'), ('CV', 'Slurve')]}


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None


def pitch_rows(row):
    result = []
    for code, (name, stuff_code) in PITCHES.items():
        usage = number(row.get(f'pfx{code}%'))
        if usage is None or usage <= 0:
            continue
        parts = [(code, name, stuff_code)]
        if code in SUBTYPES:
            children = [(c, n, None) for c, n in SUBTYPES[code] if (number(row.get(f'pfx{c}%')) or 0) > 0]
            total = sum(number(row.get(f'pfx{c}%')) or 0 for c, _, _ in children)
            if children and math.isclose(total, usage, abs_tol=1e-6):
                parts = children  # Do not count both a pitch family and its subtypes.
        for c, n, model in parts:
            share = number(row.get(f'pfx{c}%'))
            result.append(dict(key=c, name=n, usage=share,
                velocity=number(row.get(f'pfxv{c}')), arm_angle=number(row.get(f'pfxaa{c}')),
                horizontal=number(row.get(f'pfx{c}-X')), vertical=number(row.get(f'pfx{c}-Z')),
                stuff=number(row.get(f'sp_s_{model}')) if model else None,
                weight=(number(row.get('Pitches')) or 0) * share))
    return result


def pitching_visuals(pool, row):
    pitches = pitch_rows(row)
    hand = row.get('Throws') if row.get('Throws') in ('L', 'R') else None
    peers = pool[pool.Throws.eq(hand)] if hand and 'Throws' in pool else pool.iloc[:0]
    peer_pitches = [p for r in peers.to_dict('records') for p in pitch_rows(r)]
    for pitch in pitches:
        matching = [p for p in peer_pitches if p['key'] == pitch['key'] and p['weight'] > 0]
        benchmark = {}
        for metric in ('horizontal', 'vertical'):
            eligible = [p for p in matching if p[metric] is not None]
            weight = sum(p['weight'] for p in eligible)
            benchmark[metric] = sum(p[metric] * p['weight'] for p in eligible) / weight if weight else None
            benchmark[metric + '_pitchers'] = len(eligible)
        pitch['mlb'] = benchmark
        del pitch['weight']
    covered = [p for p in pitches if p['arm_angle'] is not None]
    share = sum(p['usage'] for p in covered)
    angle = sum(p['arm_angle'] * p['usage'] for p in covered) / share if share else None
    return dict(hand=hand, pitches=sorted(pitches, key=lambda p: -p['usage']), arm_angle=angle,
                arm_angle_coverage=share, stuff=number(row.get('sp_stuff')),
                location=number(row.get('sp_location')), pitching=number(row.get('sp_pitching')))


def visuals(data, player_id, season, kind):
    ids = data._resolve(player_id)
    pool, refreshing = data.season_snapshot(kind, season)
    mask = pd.Series(False, index=pool.index)
    for key in ('IDfg', 'mlbam_id'):
        if key in pool and pd.notna(ids.get(key)):
            mask |= pool[key].eq(ids[key]).fillna(False)
    rows = pool[mask]
    base = dict(season=season, kind=kind, refreshing=refreshing, source='FanGraphs', available=not rows.empty)
    if rows.empty:
        return base
    # Season leaderboards are one combined row per player, including traded players.
    row = rows.iloc[0].to_dict()
    if kind == 'pitching':
        return {**base, **pitching_visuals(pool, row)}
    return {**base, 'bats': row.get('Bats'), 'directions': {key: number(row.get(key)) for key in ('Pull%', 'Cent%', 'Oppo%')},
            'contact': {key: number(row.get(key)) for key in ('BB%', 'K%', 'HardHit%', 'Barrel%', 'GB%', 'LD%', 'FB%')}}
