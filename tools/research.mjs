// Recompute from independent checkpoint and record pins, without Python or SQLite.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {join} from 'node:path'
import {realpathSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {readFile} from './replay.mjs'
import {verifyPair} from './pair_policy.mjs'

const hash = data => createHash('sha256').update(data).digest('hex')
const ids = 'subject session experiment run_id seq predictor reference'.split(' ')
const pins = ['catalog_sha256','checkpoint_sha256','record_sha256']
const header = [...ids,'epoch','decision_ns','outcome','policy_sha256',...pins]
for (const s of ['imu','vision']) {
  for (const key of 'device clock n source_ns capture_lo_ns capture_hi_ns received_ns predictor_visible_ns evidence_known_ns'.split(' ')) {
    header.push(s+'_'+key)
  }
}
header.push('frame','visible_ns','skew_lo_ns','skew_hi_ns','ax[m/s^2]','ay[m/s^2]','cx[m]','cy[m]')

export function verifyTable(root, planPin, file, tablePin) {
  const raw = readFile(join(root,'plan.json'),1048576)
  const csv = readFile(file,1048576)
  assert.equal(hash(raw), planPin)
  assert.equal(hash(csv), tablePin)
  const plan = JSON.parse(raw)
  assert.deepEqual(Object.keys(plan).sort(), ['policy','schema','windows'])
  assert.equal(plan.schema,'kinet.research-plan/1')
  assert.ok(Array.isArray(plan.windows) && plan.windows.length && plan.windows.length <= 512)
  const lines = new TextDecoder('utf-8',{fatal:true}).decode(csv).split('\n')
  assert.equal(lines.shift(),header.join(','))
  assert.equal(lines.pop(),'')
  assert.equal(lines.length,plan.windows.length)
  const owners = new Map(), groups = new Map(), last = new Map()
  const outcomes = {}
  for (const [i,w] of plan.windows.entries()) {
    assert.deepEqual(Object.keys(w).sort(),[...ids,...pins,'epoch','decision_ns'].sort())
    const labels = ids.map(k=>w[k])
    for (const name of labels) assert.match(name,/^[A-Za-z][A-Za-z0-9_-]{0,63}$/)
    const group = labels.slice(0,3).join(',')
    const identity = [...labels.slice(3),w.epoch].join(',')
    assert.equal(owners.get(w.run_id) ?? group,group)
    assert.equal(groups.get(group) ?? identity,identity)
    assert.ok(w.decision_ns > (last.get(group) ?? -1))
    last.set(group,w.decision_ns)
    groups.set(group,identity)
    owners.set(w.run_id,group)
    const dir = join(root,String(i))
    const expected = {sha256:w.checkpoint_sha256,run_id:w.run_id,seq:w.seq,predictor:w.predictor,
      reference:w.reference,epoch:w.epoch,as_of_ns:w.decision_ns}
    const r = verifyPair(readFile(join(dir,'cut0')),expected,plan.policy,w.catalog_sha256,
                         readFile(join(dir,'pair.json'),1048576),w.record_sha256)
    const p = r.result
    const outcome = p.status==='missing_confirmed' && r.confirmed.vision && r.confirmed.imu ? 'filtered' : p.status
    outcomes[outcome] = (outcomes[outcome] ?? 0)+1
    const cells = lines[i].split(',')
    const prefix = [...labels,w.epoch,w.decision_ns,outcome,r.policy_sha256,...pins.map(k=>w[k])]
    assert.equal(cells.length,header.length)
    if (!p.pair) {
      assert.deepEqual(cells,prefix.map(String).concat(Array(header.length-prefix.length).fill('')))
      continue
    }
    const {imu:a,vision:b} = p.pair
    let visible = 0
    for (const s of [a,b]) {
      prefix.push(s.device,s.clock,s.n,s.source_ns,...s.capture_ns,s.received_ns,s.predictor_visible_ns,s.evidence_known_ns)
      visible = Math.max(visible,s.evidence_known_ns,s.predictor_visible_ns)
    }
    prefix.push('world_xy',visible,...p.skew_ns)
    assert.deepEqual(cells.slice(0,-4),prefix.map(String))
    const values = cells.slice(-4)
    for (const v of values) assert.match(v,/^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]?\d+)?$/)
    assert.deepEqual(values.map(Number),[a.values.ax,a.values.ay,b.values.cx,b.values.cy])
  }
  return {windows:lines.length, outcomes, table_sha256:tablePin}
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    assert.equal(process.argv.length,6)
    console.log(JSON.stringify(verifyTable(...process.argv.slice(2))))
  } catch {
    console.error('Rejected plan, record, checkpoint or decision table')
    process.exitCode = 1
  }
}
