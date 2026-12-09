import type { Kind } from './api'
export type StatcastPreset = { id: string; label: string; x: string; y: string; value: string; description: string }
const expected: StatcastPreset[] = [
  { id: 'woba', label: 'xwOBA vs wOBA', x: 'est_woba', y: 'woba', value: 'pa', description: 'Expected contact outcomes vs actual offensive results. Above the diagonal means actual wOBA exceeds xwOBA; this gap alone is not a forecast.' },
  { id: 'average', label: 'xBA vs AVG', x: 'est_ba', y: 'ba', value: 'pa', description: 'Expected batting average vs actual batting average. Above the diagonal means actual AVG exceeds xBA.' },
]
export const statcastPresets: Record<Kind, StatcastPreset[]> = {
  batting: [
    ...expected,
    { id: 'bat-speed', label: 'Bat speed vs Barrel%', x: 'avg_bat_speed', y: 'brl_percent', value: 'bip', description: 'Swing speed vs how often batted balls combine strong exit velocity and launch angle. Upper right pairs speed with quality contact.' },
    { id: 'contact-quality', label: 'HardHit% vs Barrel%', x: 'ev95percent', y: 'brl_percent', value: 'bip', description: 'Hard contact frequency vs barrel frequency. Separates hitting hard from hitting hard at productive launch angles.' },
    { id: 'swing-tradeoff', label: 'Bat speed vs Whiff%', x: 'avg_bat_speed', y: 'whiff_per_swing', value: 'pa', description: 'Swing speed vs swings that miss. Lower right combines faster swings with fewer misses.' },
    { id: 'squared-up', label: 'Squared-up% vs Blast%', x: 'squared_up_per_swing', y: 'blast_per_swing', value: 'pa', description: 'Squared-up contact per swing vs blasts per swing. Blasts combine a squared-up swing with high bat speed.' },
    { id: 'exit-angle', label: 'Exit velocity vs Launch angle', x: 'avg_hit_speed', y: 'avg_hit_angle', value: 'brl_percent', description: 'Average contact speed and trajectory, with larger bubbles for higher barrel rates. Averages can conceal a wide spread of batted-ball outcomes.' },
  ],
  pitching: [
    ...expected,
    { id: 'era', label: 'xERA vs ERA', x: 'xera', y: 'era', value: 'pa', description: 'Expected ERA vs actual ERA. Below the diagonal means fewer earned runs allowed than xERA suggests; neither describes every aspect of pitching.' },
    { id: 'contact-allowed', label: 'HardHit% vs Barrel% allowed', x: 'ev95percent', y: 'brl_percent', value: 'bip', description: 'Quality of contact allowed. Lower left means fewer hard-hit balls and barrels.' },
    { id: 'velocity-results', label: 'Fastball velocity vs xwOBA', x: 'ff_avg_speed', y: 'est_woba', value: 'pa', description: 'Four-seam velocity vs overall expected wOBA allowed. Lower right pairs velocity with better overall contact outcomes; xwOBA covers the full arsenal.' },
  ],
}
