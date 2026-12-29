// Verify a Python record with an independently pinned JS replay.
import {createHash} from 'node:crypto'
import {realpathSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
import {readFile, replay} from './replay.mjs'
import {selectPair} from './interval_pair.mjs'

const digest = x => createHash('sha256').update(x).digest('hex')

export function verifyPair(bytes, expected, policy, catalogPin, record, recordPin) {
  assert.ok(Buffer.isBuffer(record) && record.length <= 1048576 && digest(record) === recordPin)
  assert.ok(typeof catalogPin === 'string' && /^[a-f0-9]{64}$/.test(catalogPin))
  const {max_age_ns, max_skew_ns, min_lead_ns, schema} = policy
  assert.equal(schema, 'kinet.pair-policy/1')
  const canonical = {max_age_ns, max_skew_ns, min_lead_ns, schema}
  assert.deepEqual(policy, canonical)
  for (const value of [max_age_ns, max_skew_ns, min_lead_ns]) {
    assert.ok(Number.isSafeInteger(value) && value >= 0)
  }
  const w = replay(bytes, expected)
  const confirmed = {imu: 0, vision: 0}
  const rows = []
  for (const row of w.rows) {
    confirmed[row.stream]++
    if (row.capture_ns[0] < w.as_of_ns - max_age_ns) continue
    if (row.delivery_evidence_ns > w.as_of_ns - min_lead_ns) continue
    rows.push(row)
  }
  const result = selectPair({...w, rows}, max_skew_ns)
  const calculated = {schema: 'kinet.pair-record/1', policy, policy_sha256: digest(JSON.stringify(canonical)),
    catalog_sha256: catalogPin, confirmed, result}
  assert.deepEqual(JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(record)), calculated)
  return calculated
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    const [cut, sha256, run_id, seq, predictor, reference, epoch, decision, schema, skew, age,
      lead, catalogPin, record, pin] = process.argv.slice(2)
    assert.equal(process.argv.length, 17)
    for (const x of [epoch, decision, skew, age, lead]) assert.match(x, /^(0|[1-9][0-9]*)$/)
    const output = verifyPair(readFile(cut), {sha256, run_id, seq, predictor, reference,
      epoch: Number(epoch), as_of_ns: Number(decision)}, {schema, max_skew_ns: Number(skew),
      max_age_ns: Number(age), min_lead_ns: Number(lead)}, catalogPin, readFile(record, 1048576), pin)
    console.log(JSON.stringify(output))
  } catch {
    console.error('Rejected policy, source, decision or stored result')
    process.exitCode = 1
  }
}
