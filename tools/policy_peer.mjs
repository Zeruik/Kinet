import {verifyPair} from './pair_policy.mjs'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'

const jobs = JSON.parse(readFileSync(0, 'utf8'))
for (const job of jobs) {
  const {cut, expected, policy, seal, record, pin} = job
  const report = verifyPair(readFileSync(cut), expected, policy, seal, readFileSync(record), pin)
  assert.equal(report.result.status, job.outcome)
}
console.log('Independent Node verified', jobs.length, process.version, process.arch)
