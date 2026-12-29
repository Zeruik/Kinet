// Detached research reader. No original archive or Python process required.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {realpathSync} from 'node:fs'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {readFile} from './replay.mjs'

const digest = b => createHash('sha256').update(b).digest('hex')
const schemaPin = 'e619c08c24a22aa60b3f873dd7022fd2f7b0073532e44da06982de9770fe0117'
const fields = (o,names) => assert.deepEqual(Object.keys(o).sort(),names.split(' ').sort())
function canonical(v) {
  if (Array.isArray(v)) return '['+v.map(canonical).join(',')+']'
  if (v && typeof v === 'object') {
    return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}'
  }
  return JSON.stringify(v)
}
function number(x) {
  assert.ok(Number.isSafeInteger(x) && x>=0)
  return x
}
function integer(s) {
  assert.match(s,/^(0|[1-9]\d{0,15})$/)
  return number(Number(s))
}
const label = s => assert.match(s,/^[A-Za-z][A-Za-z0-9_-]{0,63}$/)

function measurements(r, policy, now, columns) {
  assert.equal(r.frame,'world_xy')
  const times = []
  const intervals = ['imu','vision'].map(s=>{
    const read = k => integer(r[s+'_'+k])
    label(r[s+'_clock'])
    label(r[s+'_device'])
    assert.ok(read('n') < 2**32)
    read('source_ns')
    const lo = read('capture_lo_ns'), hi = read('capture_hi_ns'), rx = read('received_ns')
    const seen = read('predictor_visible_ns'), proof = read('evidence_known_ns')
    assert.ok(lo<=hi && hi<=rx && rx<=seen && rx<=proof && now-lo<=policy.max_age_ns)
    times.push(seen,proof)
    return [lo,hi]
  })
  const gate = Math.max(...times)
  assert.equal(integer(r.visible_ns),gate)
  assert.ok(now-gate>=policy.min_lead_ns)
  const [[a,b],[c,d]] = intervals
  assert.equal(integer(r.skew_lo_ns), Math.max(0,c-b,a-d))
  assert.equal(integer(r.skew_hi_ns), Math.max(d-a,b-c))
  assert.ok(Math.max(d-a,b-c)<=policy.max_skew_ns)
  return columns.slice(-4).map(k=>{
    assert.match(r[k],/^-?(0|[1-9]\d*)(\.\d+)?(e[+-]?\d+)?$/)
    assert.ok(Number.isFinite(Number(r[k])))
    return Number(r[k])
  })
}

export function verify(folder,pin) {
  const raw = readFile(join(folder,'manifest.json'),1048576)
  const csv = readFile(join(folder,'decisions.csv'),1048576)
  assert.equal(digest(raw),pin)
  const m = JSON.parse(raw)
  assert.ok(raw.equals(Buffer.from(canonical(m))))
  fields(m,'schema contract plan plan_sha256 policy_sha256 table_sha256 diagnostics')
  assert.equal(m.schema,'kinet.research-exchange/1')
  assert.equal(digest(canonical(m.contract)),schemaPin)
  assert.equal(digest(csv),m.table_sha256)
  assert.equal(digest(canonical(m.plan)),m.plan_sha256)
  fields(m.plan,'schema policy windows')
  const {policy, windows} = m.plan
  assert.equal(m.plan.schema,'kinet.research-plan/1')
  assert.equal(digest(canonical(policy)),m.policy_sha256)
  fields(policy,'schema max_age_ns min_lead_ns max_skew_ns')
  assert.equal(policy.schema,'kinet.pair-policy/1')
  for (const x of [policy.max_age_ns,policy.min_lead_ns,policy.max_skew_ns]) number(x)
  assert.ok(Array.isArray(windows) && windows.length>=1 && windows.length<=512)
  assert.ok(Array.isArray(m.diagnostics) && m.diagnostics.length===windows.length)
  const lines = csv.toString('latin1').split('\n')
  const columns = m.contract.fields
  assert.equal(lines.shift(),columns.join(','))
  assert.equal(lines.pop(),'')
  assert.equal(lines.length,windows.length)
  const owners = new Map(), groups = new Map(), last = new Map()
  const features = [], outcomes = {}
  for (const [i,w] of windows.entries()) {
    fields(w,'subject session experiment run_id seq predictor reference epoch decision_ns catalog_sha256 checkpoint_sha256 record_sha256')
    for (const k of columns.slice(0,7)) label(w[k])
    for (const k of ['catalog_sha256','record_sha256','checkpoint_sha256']) assert.match(w[k],/^[a-f0-9]{64}$/)
    const group = [w.subject,w.session,w.experiment].join(',')
    const identity = [w.run_id,w.seq,w.predictor,w.reference,number(w.epoch)].join(',')
    assert.equal(owners.get(w.run_id) ?? group,group)
    assert.equal(groups.get(group) ?? identity,identity)
    assert.ok(number(w.decision_ns) > (last.get(group) ?? -1))
    owners.set(w.run_id,group)
    groups.set(group,identity)
    last.set(group,w.decision_ns)
    const cells = lines[i].split(',')
    assert.equal(cells.length,columns.length)
    const r = Object.fromEntries(columns.map((k,j)=>[k,cells[j]]))
    for (const [k,v] of Object.entries(w)) assert.equal(r[k],String(v))
    assert.equal(r.policy_sha256,m.policy_sha256)
    const diag = m.diagnostics[i]
    fields(diag,'outcome missing')
    assert.equal(r.outcome,diag.outcome)
    assert.ok(m.contract.outcomes.includes(r.outcome))
    assert.ok(diag.missing && typeof diag.missing==='object' && !Array.isArray(diag.missing))
    assert.equal(Object.keys(diag.missing).length>0,r.outcome==='missing_confirmed')
    for (const [key,value] of Object.entries(diag.missing)) {
      assert.ok(['imu','vision'].includes(key) && m.contract.missing_stream_reasons.includes(value))
    }
    outcomes[r.outcome] = (outcomes[r.outcome] ?? 0)+1
    if (r.outcome==='matched') features.push([i, measurements(r,policy,w.decision_ns,columns)])
    else assert.ok(cells.slice(columns.indexOf('record_sha256')+1).every(x=>x===''))
  }
  return {windows:windows.length,features,outcomes}
}

if (process.argv[1] && import.meta.url===pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    assert.equal(process.argv.length,4)
    console.log(JSON.stringify(verify(process.argv[2],process.argv[3])))
  } catch {
    console.error('Invalid manifest, policy or decision table')
    process.exitCode = 1
  }
}
