import {readFileSync} from 'node:fs'
import {replay} from './replay.mjs'
import assert from 'node:assert/strict'

const bytes = readFileSync(process.argv[2])
const expected = {sha256: process.argv[3], run_id: 'corridor', seq: 'first',
  predictor: 'pose', reference: 'trial-host', epoch: 0, as_of_ns: 3200000000}
const times = []
for (let i = 0; i < 110; i++) {
  const t = performance.now()
  const {rows} = replay(bytes, expected)
  const elapsed = performance.now() - t
  assert.deepEqual(rows.filter(r => r.stream === 'imu').map(r => r.n).sort(), [34,35,36,37,39])
  assert.deepEqual(rows.filter(r => r.stream === 'vision').map(r => r.n), [1,2,3,4])
  if (i >= 10) times.push(elapsed)
}
times.sort((a,b) => a-b)
console.log(JSON.stringify({node: process.version, arch: process.arch, bytes: bytes.length,
  samples: times.length, p50_ms: times[49], p95_ms: times[94], maxRSS_KiB: process.resourceUsage().maxRSS}))
