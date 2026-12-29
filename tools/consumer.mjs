// Process one pinned checkpoint. No persistent state or external effects here.
import {advance} from './replay.mjs'
import {createHash} from 'node:crypto'
import {realpathSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'

export function latest(window) {
  const streams = {}
  for (const name of ['imu', 'vision']) {
    const rows = window.rows.filter(r => r.stream === name)
    const last = rows.reduce((a,b) => !a || b.n > a.n ? b : a, null)
    streams[name] = last && {n: last.n, capture_ns: last.capture_ns, values: last.values,
      units: last.units, predictor_visible_ns: last.predictor_visible_ns,
      evidence_known_ns: last.evidence_known_ns}
  }
  return {schema: 'kinet.latest-pair/1', as_of_ns: window.as_of_ns, streams}
}

export function processCut(request) {
  assert.ok(Number(process.versions.node.split('.')[0]) >= 22)
  const {checkpoint, expected, prior, saved} = request
  const step = advance(Buffer.from(checkpoint, 'base64'), expected,
    prior && {bytes: Buffer.from(prior.receipt, 'base64'), sha256: prior.pin})
  assert.equal(step.status, 'accepted')
  const output = latest(step.window)
  if (saved) {
    const data = Buffer.from(saved.output, 'base64')
    assert.equal(createHash('sha256').update(data).digest('hex'), saved.output_sha256)
    assert.deepEqual(JSON.parse(data), output)
    assert.deepEqual(JSON.parse(Buffer.from(saved.receipt, 'base64')), step.receipt)
    assert.equal(saved.checkpoint_sha256, expected.sha256)
    assert.equal(saved.index, step.receipt.index)
  }
  return {receipt: step.receipt, output}
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    const chunks = []
    let size = 0
    for await (const chunk of process.stdin) {
      size += chunk.length
      if (size > 24 * 1024 * 1024) throw new Error()
      chunks.push(chunk)
    }
    console.log(JSON.stringify(processCut(JSON.parse(Buffer.concat(chunks)))))
  } catch {
    console.error('Rejected consumer request')
    process.exitCode = 1
  }
}
