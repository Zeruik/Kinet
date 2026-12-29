import {advance, replay} from './replay.mjs'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'

const [root, sha256, previous] = process.argv.slice(2)
const bytes = readFileSync(join(root, 'state-1'))
const prior = {bytes: readFileSync(join(root, 'ack-0')), sha256: previous}
const expected = {sha256, run_id: 'corridor', seq: 'first', predictor: 'pose',
  reference: 'trial-host', epoch: 0, as_of_ns: 3240000000}
const baseline = () => replay(bytes, expected)
const sequence = () => advance(bytes, expected, prior)
assert.deepEqual(sequence().window, baseline())
assert.deepEqual(sequence().receipt, JSON.parse(readFileSync(join(root, 'ack-1'))))
const samples = {baseline: [], sequence: []}
for (let i = 0; i < 110; i++) {
  const pair = [baseline, sequence]
  if (i % 2) pair.reverse()
  for (const fn of pair) {
    const t = performance.now()
    fn()
    if (i >= 10) samples[fn.name].push(performance.now() - t)
  }
}
for (const [method, values] of Object.entries(samples)) {
  values.sort((a,b) => a-b)
  console.log(JSON.stringify({method, p50_ms: values[49], p95_ms: values[94]}))
}
console.log(process.version, process.arch, bytes.length, prior.bytes.length,
  'combined peak KiB', process.resourceUsage().maxRSS)
