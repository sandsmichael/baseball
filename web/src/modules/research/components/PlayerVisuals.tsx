import { useState, type CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { PlayerProfile } from '../api'
import './player-visuals.css'

type ReleaseMeasurement = { extension: number | null; distance: number | null; extension_pitches: number; distance_pitches: number; distance_derived: boolean }
type Release = { overall: ReleaseMeasurement; pitches: Record<string, ReleaseMeasurement> }
type Pitch = { key: string; name: string; usage: number; velocity: number | null; arm_angle: number | null;
  horizontal: number | null; vertical: number | null; stuff: number | null;
  mlb: { horizontal: number | null; vertical: number | null; horizontal_pitchers: number; vertical_pitchers: number } }
type Visuals = { available: boolean; season: number; source: string; refreshing: boolean; hand?: string | null;
  arm_angle?: number | null; arm_angle_coverage?: number; stuff?: number | null; location?: number | null; pitching?: number | null;
  pitches?: Pitch[]; bats?: string; directions?: Record<string, number | null>; contact?: Record<string, number | null> }
const colors = ['#c34d43', '#287fbd', '#b68726', '#348b72', '#8464b5', '#bc6892', '#507380', '#8b744d']
const fmt = (v: number | null | undefined, digits = 1) => v == null ? '—' : v.toFixed(digits)
const pct = (v: number | null | undefined) => v == null ? '—' : `${(v * 100).toFixed(1)}%`
const horizontalDirection = (value: number | null, hand?: string | null) => value == null || value === 0 || !['L', 'R'].includes(hand ?? '') ? '' : (value < 0) === (hand === 'R') ? 'arm-side' : 'glove-side'
const diff = (a: number | null, b: number | null) => a == null || b == null ? '—' : `${a - b >= 0 ? '+' : ''}${(a - b).toFixed(1)}″`

export function isPitcher(p: PlayerProfile) {
  const position = String(p.bio.position ?? '').toUpperCase()
  if (['P', 'SP', 'RP', 'TWP', 'PITCHER'].includes(position)) return true
  if (position) return false
  // Unknown historical positions: use workload, never batting WAR.
  const innings = Number(p.career.pitching?.IP ?? 0)
  const appearances = Number(p.career.batting?.PA ?? 0)
  return p.pitching.rows.length > 0 && (p.batting.rows.length === 0 || innings * 3 > appearances)
}

export function PlayerVisuals({ p, pitcher }: { p: PlayerProfile; pitcher: boolean }) {
  const seasons = [...new Set((pitcher ? p.pitching : p.batting).rows.map(r => Number(r.Season)).filter(Number.isFinite))].sort((a, b) => b - a)
  const [chosenSeason, setSeason] = useState<number | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const season = chosenSeason ?? seasons[0]
  const id = p.ids.IDfg ?? p.ids.mlbam_id
  const kind = pitcher ? 'pitching' : 'batting'
  const query = useQuery({ queryKey: ['player-visuals', id, season, kind],
    queryFn: ({ signal }) => api.get<Visuals>(`/research/players/${id}/visuals`, { season, kind }, { signal }),
    enabled: !!id && season != null, staleTime: 5 * 60_000, retry: false })
  const release = useQuery({ queryKey: ['player-release', id, season],
    queryFn: ({ signal }) => api.get<Release>(`/research/players/${id}/release`, { season }, { signal }),
    enabled: pitcher && !!id && season != null, staleTime: 30 * 60_000, retry: false })
  const releaseMeasurement = selected ? release.data?.pitches[selected] : release.data?.overall
  if (!seasons.length) return null
  const data = query.data
  const pitch = data?.pitches?.find(x => x.key === selected)
  return <section className="player-visuals" aria-label={pitcher ? 'Pitcher graphics' : 'Hitter graphics'}>
    <header className="pv-heading"><div><p className="pv-kicker">{pitcher ? 'PITCH DESIGN' : 'AT THE PLATE'}</p><h2>{pitcher ? 'Delivery & arsenal' : 'Contact & approach'}</h2></div>
      <label>Season <select aria-label="Graphics season" value={season} onChange={e => { setSeason(Number(e.target.value)); setSelected(null) }}>{seasons.map(s => <option key={s}>{s}</option>)}</select></label>
    </header>
    {query.isPending && <p role="status" className="pv-message">Loading {pitcher ? 'pitch' : 'hitting'} measurements…</p>}
    {query.isError && <p role="alert" className="pv-message">Couldn’t load measurements. <button onClick={() => void query.refetch()}>Retry</button></p>}
    {data && !data.available && <p className="pv-message">No measurements stored for this season. Season-by-season statistics remain below.</p>}
    {data?.available && (pitcher ? <>
      <div className="pv-layout">
        <div className="pv-delivery"><h3>Arm slot <span>{pitch?.name ?? 'Full arsenal'}</span></h3><ArmDiagram data={data} pitch={pitch} release={releaseMeasurement} />
          <p className="pv-note">{data.hand === 'L' ? 'Left-handed' : data.hand === 'R' ? 'Right-handed' : 'Hand unavailable'} · schematic from the batter’s view. Angle above horizontal; 0° = sidearm.</p>
          {release.isFetching && <p role="status" className="pv-note">Loading release measurements…</p>}
          {release.isError && <p className="pv-note">Release measurements unavailable. <button onClick={() => void release.refetch()}>Retry</button></p>}
          {releaseMeasurement && <p className="pv-note">Statcast release sample: {releaseMeasurement.extension_pitches.toLocaleString()} extension / {releaseMeasurement.distance_pitches.toLocaleString()} distance measurements.{releaseMeasurement.distance_derived ? ' Distance estimated as 60.5 ft minus extension.' : ''}</p>}
          {!pitch && (data.arm_angle_coverage ?? 0) < .999 && <p className="pv-note">Arm-angle coverage: {pct(data.arm_angle_coverage)} of pitch usage.</p>}
        </div>
        <div className="pv-mix"><h3>Pitch mix <span>Usage · mph · Stuff+</span></h3>
          <button className="pv-reset" aria-pressed={!selected} onClick={() => setSelected(null)}>Full arsenal</button>
          {(data.pitches ?? []).map((x, i) => <button className="pv-pitch" key={x.key} aria-pressed={selected === x.key} onClick={() => setSelected(selected === x.key ? null : x.key)} style={{ '--pitch-color': colors[i % colors.length] } as CSSProperties}>
            <span className="pv-pitch-name"><i />{x.name}</span><span className="pv-pitch-values"><strong>{pct(x.usage)}</strong><span>{fmt(x.velocity)} <small>mph</small></span><span>{fmt(x.stuff, 0)} <small>Stuff+</small></span></span>
            <span className="pv-track"><span style={{ width: `${x.usage * 100}%` }} /></span>
          </button>)}
          {!data.pitches?.length && <p className="pv-message">Pitch mix unavailable for this season.</p>}
          <p className="pv-note">Select a pitch to inspect its arm angle and movement. — means unavailable.</p>
        </div>
        <div className="pv-movement"><h3>Pitch movement <span>FanGraphs · catcher’s view</span></h3><Movement pitches={data.pitches ?? []} selected={selected} hand={data.hand} />
          <div className="pv-legend"><span>● Pitcher</span><span>○ MLB · same hand &amp; pitch</span></div>
          <p className="pv-note">Positive vertical break means less drop than a gravity-only pitch—not upward flight. Left is {data.hand === 'R' ? 'arm-side' : data.hand === 'L' ? 'glove-side' : 'catcher-left'}; right is {data.hand === 'R' ? 'glove-side' : data.hand === 'L' ? 'arm-side' : 'catcher-right'}. Dashed lines connect each pitch to its MLB average; they are not pitch trajectories.</p>
          <p className="pv-note">Same season, pitch type and throwing hand; FanGraphs averages weighted by estimated pitch count. These are not Baseball Savant’s velocity/release-matched comparisons.</p>
          {pitch && <p className="pv-note" aria-label="Selected pitch movement">{pitch.name}: {fmt(pitch.horizontal == null ? null : Math.abs(pitch.horizontal))}″ {horizontalDirection(pitch.horizontal, data.hand)}; {fmt(pitch.vertical)}″ vertical break relative to gravity-only flight. MLB: {fmt(pitch.mlb.horizontal == null ? null : Math.abs(pitch.mlb.horizontal))}″ {horizontalDirection(pitch.mlb.horizontal, data.hand)} / {fmt(pitch.mlb.vertical)}″ vertical break.</p>}
        </div>
      </div>
      <div className="pv-comparison"><table aria-label="Pitch movement compared with MLB"><thead><tr><th>Pitch</th><th title="Catcher’s view: negative is left, positive is right">Horizontal break</th><th>MLB</th><th>Δ vs MLB</th><th title="Relative to gravity-only flight; positive means less drop, not upward flight">Vertical break</th><th>MLB</th><th>Δ vs MLB</th></tr></thead><tbody>{(data.pitches ?? []).map(x => <tr key={x.key} data-selected={selected === x.key}><th>{x.name}</th><td>{fmt(x.horizontal)}″ {horizontalDirection(x.horizontal, data.hand)}</td><td title={`${x.mlb.horizontal_pitchers} pitchers in the reference`}>{fmt(x.mlb.horizontal)}″</td><td>{diff(x.horizontal, x.mlb.horizontal)}</td><td>{fmt(x.vertical)}″</td><td title={`${x.mlb.vertical_pitchers} pitchers in the reference`}>{fmt(x.mlb.vertical)}″</td><td>{diff(x.vertical, x.mlb.vertical)}</td></tr>)}</tbody></table></div>
      <details className="pv-notes"><summary>Measurement notes</summary><p>Source: stored FanGraphs season leaderboards. Pitch counts for weighting are total pitches × pitch usage. Arm angle is usage-weighted over available pitch measurements. Slider and curveball subtypes replace their parent family only when their usage accounts for the entire family; otherwise the family is shown. Stuff+, Location+ and Pitching+ use the published models, with 100 as the league-average reference. Subtypes without a separately reported Stuff+ score remain blank. Higher vertical movement means more lift relative to a spinless trajectory, not the pitch’s total rise or drop. Horizontal signs use the catcher’s view; left is negative, right positive. Averages are descriptive and not adjusted for velocity or release point. Release measurements come from regular-season Statcast pitches. Extension is distance toward home from the rubber. Distance from home plate is the longitudinal release coordinate (release_pos_y), not the three-dimensional flight path; if unavailable, it is estimated as 60.5 ft minus extension and labeled accordingly. Release and arm-angle measurements use different sources and may have different sample coverage. Missing data is never treated as zero. <a href="https://library.fangraphs.com/interpreting-pitchfx-data/" target="_blank" rel="noreferrer">Movement definitions ↗</a></p></details>
    </> : <HitterGraphic data={data} />)}
  </section>
}

function ArmDiagram({ data, pitch, release }: { data: Visuals; pitch?: Pitch; release?: ReleaseMeasurement }) {
  const angle = pitch ? pitch.arm_angle : data.arm_angle
  const handKnown = data.hand === 'L' || data.hand === 'R'
  const radians = (angle ?? 0) * Math.PI / 180
  const direction = data.hand === 'L' ? 1 : -1
  const sx = data.hand === 'L' ? 202 : 148, sy = 142
  const hx = sx + direction * 108 * Math.cos(radians), hy = sy - 108 * Math.sin(radians)
  const ax = sx + direction * 42 * Math.cos(radians), ay = sy - 42 * Math.sin(radians)
  const sweep = (direction === 1) === ((angle ?? 0) < 0) ? 1 : 0
  const releaseX = release?.extension != null ? 35 + release.extension / 60.5 * 365 : null
  return <svg viewBox="0 0 440 435" role="img" aria-label={`Pitcher arm-angle diagram: ${angle == null ? 'angle unavailable' : `${angle.toFixed(1)} degrees`}; Stuff+ ${fmt(data.stuff, 0)}; extension ${fmt(release?.extension, 2)} feet; distance from home plate ${fmt(release?.distance, 2)} feet`} className="pv-arm">
    <text x="285" y="37" className="pv-angle">{fmt(angle)}{angle != null ? '°' : ''}</text><text x="285" y="57" className="pv-svg-caption">{pitch ? 'PITCH ARM ANGLE' : 'AVERAGE ARM ANGLE'}</text>
    <ellipse cx="178" cy="324" rx="86" ry="9" fill="currentColor" opacity=".07" />
    <path d="M155 223 L143 275 L119 315 L143 320 L176 277 L182 244 L202 282 L232 315 L252 309 L218 267 L207 223" fill="currentColor" opacity=".22" />
    <path d="M119 313 L109 324 L147 324 L145 316 M231 313 L236 324 L266 324 L251 312" fill="currentColor" opacity=".65" />
    <path d="M150 130 Q175 120 199 131 L213 220 Q180 238 145 220 Z" fill="currentColor" opacity=".65" />
    <path d="M176 135 L177 219" stroke="var(--background)" opacity=".35" strokeWidth="2" />
    <circle cx="176" cy="104" r="22" fill="currentColor" opacity=".25" /><path d="M153 100 Q154 75 179 80 Q200 82 199 100 Z M153 100 L204 100" fill="currentColor" opacity=".8" />
    <path d={data.hand === 'L' ? 'M150 140 Q126 163 140 191 L158 178' : 'M200 140 Q224 163 211 191 L191 178'} fill="none" stroke="currentColor" strokeWidth="15" strokeLinecap="round" opacity=".4" />
    <ellipse cx={data.hand === 'L' ? 151 : 199} cy="181" rx="15" ry="19" fill="#947350" />
    {angle != null && handKnown ? <>
      <line x1={sx} y1={sy} x2={sx + direction * 118} y2={sy} stroke="currentColor" strokeDasharray="4 4" opacity=".3" />
      <path d={`M${sx + direction * 42} ${sy} A42 42 0 ${Math.abs(angle) > 180 ? 1 : 0} ${sweep} ${ax} ${ay}`} fill="none" stroke="var(--primary)" strokeWidth="2" />
      <line x1={sx} y1={sy} x2={hx} y2={hy} stroke="currentColor" strokeWidth="14" strokeLinecap="round" opacity=".6" />
      <line x1={sx} y1={sy} x2={hx} y2={hy} stroke="var(--primary)" strokeWidth="3" />
      <circle cx={hx} cy={hy} r="8" fill="var(--background)" stroke="var(--primary)" strokeWidth="2" />
    </> : <text x="20" y="76" className="pv-svg-caption">{handKnown ? 'ANGLE UNAVAILABLE' : 'THROWING HAND UNAVAILABLE'}</text>}
    <g transform="translate(330 114)"><text className="pv-svg-caption">STUFF+</text><text y="33" className="pv-score">{fmt(data.stuff, 0)}</text><text y="54" className="pv-svg-caption">100 = MLB AVG</text>
      <text y="90" className="pv-svg-caption">LOCATION+</text><text y="114" className="pv-subscore">{fmt(data.location, 0)}</text>
      <text y="148" className="pv-svg-caption">PITCHING+</text><text y="172" className="pv-subscore">{fmt(data.pitching, 0)}</text>
      {pitch && <><text y="206" className="pv-svg-caption">PITCH STUFF+</text><text y="230" className="pv-subscore">{fmt(pitch.stuff, 0)}</text></>}
    </g>
    <line x1="35" y1="380" x2="400" y2="380" stroke="currentColor" opacity=".25" />
    <rect x="31" y="375" width="8" height="10" fill="currentColor" opacity=".4" />
    <path d="M399 374 L409 374 L413 380 L409 386 L399 386 Z" fill="currentColor" opacity=".6" />
    {releaseX != null && <><line x1="35" y1="380" x2={releaseX} y2="380" stroke="var(--primary)" strokeWidth="3" /><circle cx={releaseX} cy="380" r="4" fill="var(--primary)" /></>}
    <text x="20" y="359" className="pv-svg-caption">RELEASE EXTENSION</text><text x="20" y="417" className="pv-subscore">{fmt(release?.extension, 2)} ft</text>
    <text x="215" y="359" className="pv-svg-caption">{release?.distance_derived ? 'EST. DISTANCE FROM PLATE' : 'DISTANCE FROM HOME PLATE'}</text><text x="215" y="417" className="pv-subscore">{fmt(release?.distance, 2)} ft</text>
  </svg>
}

function Movement({ pitches, selected, hand }: { pitches: Pitch[]; selected: string | null; hand?: string | null }) {
  const measured = pitches.filter(p => p.horizontal != null && p.vertical != null)
  if (!measured.length) return <p className="pv-message">Movement measurements unavailable for this season.</p>
  const extent = Math.max(24, ...measured.flatMap(p => [Math.abs(p.horizontal!), Math.abs(p.vertical!), Math.abs(p.mlb.horizontal ?? 0), Math.abs(p.mlb.vertical ?? 0)])) + 4
  const x = (v: number) => 218 + v / extent * 164, y = (v: number) => 176 - v / extent * 140
  const labels: { key: string; x: number; y: number }[] = []
  for (const p of [...measured].sort((a, b) => b.vertical! - a.vertical!)) {
    const label = { key: p.key, x: Math.min(382, x(p.horizontal!) + 10), y: y(p.vertical!) - 10 }
    while (labels.some(other => Math.abs(other.x - label.x) < 35 && Math.abs(other.y - label.y) < 14)) label.y += 14
    labels.push(label)
  }
  return <svg viewBox="0 0 440 350" role="img" aria-label="Pitch movement from catcher’s view: filled circles are this pitcher, rings are same-hand MLB pitch averages. Vertical break excludes gravity, not total rise or drop." className="pv-movement-chart">
    {[-20, -10, 0, 10, 20].map(t => <g key={t} className="pv-grid"><line x1="54" x2="382" y1={y(t)} y2={y(t)} /><line x1={x(t)} x2={x(t)} y1="36" y2="316" /><text x="43" y={y(t)+4} textAnchor="end">{t}</text><text x={x(t)} y="332" textAnchor="middle">{t}</text></g>)}
    <line x1="54" x2="382" y1={y(0)} y2={y(0)} stroke="currentColor" opacity=".35" /><line x1={x(0)} x2={x(0)} y1="36" y2="316" stroke="currentColor" opacity=".35" />
    <text x="54" y="19" className="pv-svg-caption">VERTICAL BREAK VS GRAVITY-ONLY (IN.)</text><text x="218" y="349" className="pv-svg-caption" textAnchor="middle">← {hand === 'R' ? 'ARM SIDE' : hand === 'L' ? 'GLOVE SIDE' : 'LEFT'} · CATCHER VIEW · {hand === 'R' ? 'GLOVE SIDE' : hand === 'L' ? 'ARM SIDE' : 'RIGHT'} →</text>
    {pitches.map((p, i) => p.horizontal != null && p.vertical != null && <g key={p.key} opacity={!selected || selected === p.key ? 1 : .18} style={{ color: colors[i % colors.length] }}>
      <title>{p.name}: horizontal {fmt(p.horizontal)}″ {horizontalDirection(p.horizontal, hand)}, vertical break {fmt(p.vertical)}″ relative to gravity-only flight. MLB: {fmt(p.mlb.horizontal)}″, {fmt(p.mlb.vertical)}″.</title>
      {p.mlb.horizontal != null && p.mlb.vertical != null && <><line x1={x(p.horizontal)} y1={y(p.vertical)} x2={x(p.mlb.horizontal)} y2={y(p.mlb.vertical)} stroke="currentColor" strokeDasharray="4 3" /><circle cx={x(p.mlb.horizontal)} cy={y(p.mlb.vertical)} r="7" stroke="currentColor" strokeWidth="2" fill="var(--background)" /></>}
      <circle cx={x(p.horizontal)} cy={y(p.vertical)} r="6" fill="currentColor" />
      <line x1={x(p.horizontal)} y1={y(p.vertical)} x2={labels.find(l => l.key === p.key)!.x - 2} y2={labels.find(l => l.key === p.key)!.y - 3} stroke="currentColor" opacity=".35" />
      <text x={labels.find(l => l.key === p.key)!.x} y={labels.find(l => l.key === p.key)!.y} fill="currentColor" fontSize="11" fontWeight="600">{p.key}</text>
    </g>)}
  </svg>
}

function HitterGraphic({ data }: { data: Visuals }) {
  const directions = data.directions ?? {}
  const left = data.bats === 'L' ? 'Oppo%' : 'Pull%', right = data.bats === 'L' ? 'Pull%' : 'Oppo%'
  const mixed = data.bats !== 'L' && data.bats !== 'R'
  return <div className="pv-hitter-layout">
    <div><h3>Batted-ball direction <span>{mixed ? 'Relative to batting side' : `${data.bats}-handed batter`}</span></h3>
      <svg viewBox="0 0 440 300" role="img" aria-label={`Batted-ball distribution: pull ${pct(directions['Pull%'])}, center ${pct(directions['Cent%'])}, opposite ${pct(directions['Oppo%'])}`}>
        <path d="M220 260 L56 96 A232 232 0 0 1 160 36 Z" fill="#287fbd" opacity=".18" /><path d="M220 260 L160 36 A232 232 0 0 1 280 36 Z" fill="#348b72" opacity=".18" /><path d="M220 260 L280 36 A232 232 0 0 1 384 96 Z" fill="#b68726" opacity=".18" />
        <path d="M56 96 L220 260 L384 96 M169 209 L220 158 L271 209 L220 260 Z" fill="none" stroke="currentColor" opacity=".3" /><path d="M213 257 L227 257 L227 264 L220 271 L213 264 Z" fill="currentColor" opacity=".65" />
        {[[115, 130, left], [220, 100, 'Cent%'], [325, 130, right]].map(([x,y,key]) => <g key={String(key)} transform={`translate(${x} ${y})`}><text textAnchor="middle" className="pv-subscore">{pct(directions[key as string])}</text><text y="22" textAnchor="middle" className="pv-svg-caption">{key === 'Cent%' ? 'CENTER' : key === 'Pull%' ? 'PULL' : 'OPPOSITE'}</text></g>)}
      </svg><p className="pv-note">Share of batted balls by direction.{mixed ? ' Schematic uses relative pull/opposite labels; switch-hitter data combines both sides.' : ''}</p>
    </div>
    <div><h3>Contact & discipline <span>Season rates</span></h3>{[['HardHit%', 'Hard-hit rate'], ['Barrel%', 'Barrel rate'], ['K%', 'Strikeout rate'], ['BB%', 'Walk rate'], ['GB%', 'Ground balls'], ['LD%', 'Line drives'], ['FB%', 'Fly balls']].map(([key, label]) => <div className="pv-contact" key={key}><span>{label}</span><strong>{pct(data.contact?.[key])}</strong><div className="pv-track"><span style={{ width: `${(data.contact?.[key] ?? 0) * 100}%` }} /></div></div>)}<p className="pv-note">Source: FanGraphs · Walks and strikeouts per plate appearance; hard-hit and barrel rates per batted ball. Missing rates are shown as —.</p></div>
  </div>
}
