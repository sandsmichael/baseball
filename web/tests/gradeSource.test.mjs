import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'
const source = readFileSync(new URL('../src/modules/research/gradeSource.ts', import.meta.url), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 } })
const { withGradeSource } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
const fg = { prospect_id: 'one', Name: 'One', FV: '45+', Hit: '30 / 55', Raw: '40 / 70', Hit_current: 30, Hit_future: 55, Raw_future: 70, overall_rank: 100, org_rank: 5, ETA: '2027', Risk: 'High', median_499: { raw: { median: 20 } } }
const mlb = { overall_grade: 60, grades: { Hit: 65, Power: 60, Arm: 70, Control: 50 }, overall_rank: 10, org_rank: 1, ETA: '2028' }

test('switches provider metadata and tool grades without fabricating current values', () => {
  const result = withGradeSource(fg, 'pipeline', mlb)
  assert.equal(result.FV, 60)
  assert.equal(result.Hit_current, null)
  assert.equal(result.Hit_future, 65)
  assert.equal(result.Hit, 65)
  assert.equal(result.Game_future, 60)
  assert.equal(result.Raw_future, null)
  assert.equal(result.Arm_future, 70)
  assert.equal(result.CMD_future, 50)
  assert.equal(result.overall_rank, 10)
  assert.equal(result.ETA, '2028')
  assert.equal(result.Risk, null)
  assert.equal(result.median_499, fg.median_499)
  assert.equal(fg.FV, '45+')
})

test('missing MLB data never displays FanGraphs grades under the MLB label', () => {
  const result = withGradeSource(fg, 'pipeline', null)
  for (const field of ['FV', 'Hit', 'Raw', 'Hit_current', 'Hit_future', 'Raw_future', 'overall_rank', 'org_rank', 'ETA', 'Risk']) assert.equal(result[field], null)
  assert.equal(result.Name, 'One')
})

test('switching back restores original FanGraphs values and plus grades', () => {
  assert.equal(withGradeSource(fg, 'fangraphs', mlb), fg)
  assert.equal(withGradeSource(fg, 'fangraphs').Hit, '30 / 55')
})
