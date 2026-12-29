// Kinet 0.7.0 checkpoint consumer. Only Node standard modules are required.
import {createHash} from 'node:crypto'
import {openSync, closeSync, readSync, fstatSync, realpathSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {isDeepStrictEqual as same} from 'node:util'

const limit = 16 * 1024 * 1024
const profiles = {
  imu: {ttl: 35000000, units: {ax: 'm/s^2', ay: 'm/s^2'}},
  vision: {ttl: 180000000, units: {cx: 'm', cy: 'm'}}
}
function requireThat(ok, message = 'invalid checkpoint') {
  if (!ok) throw new Error(message)
}
function fields(obj, names) {
  requireThat(obj && typeof obj === 'object' && !Array.isArray(obj) &&
    same(Object.keys(obj).sort(), names.split(' ').sort()), 'unsupported fields')
}
const tick = x => Number.isSafeInteger(x) && x >= 0
const label = x => typeof x === 'string' && x.length > 0 && x.length <= 256
const pin = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x)
const interval = a => Array.isArray(a) && a.length === 2 && a.every(tick) && a[0] <= a[1]
const anchors = a => Array.isArray(a) && a.length >= 2 && a.every(label) && new Set(a).size === a.length

function checked(bytes, expected) {
  fields(expected, 'sha256 run_id seq predictor reference epoch as_of_ns')
  requireThat(Buffer.isBuffer(bytes) && bytes.length <= limit && pin(expected.sha256) &&
    createHash('sha256').update(bytes).digest('hex') === expected.sha256, 'checkpoint digest mismatch')
  const state = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes))
  fields(state, 'schema identity index previous high receipt proof_sha256 window')
  const {identity: id, window: w, index} = state
  fields(id, 'run_id seq predictor reference epoch processor streams')
  fields(w, 'schema run_id seq predictor reference epoch processor as_of_ns rows')
  requireThat(state.schema === 'kinet.clock-checkpoint/1' && w.schema === 'kinet.rolling-window/1')
  requireThat(tick(index) && index > 0 && (index === 1 ? state.previous === null : pin(state.previous)) &&
    pin(state.receipt) && pin(state.proof_sha256))
  for (const key of ['run_id', 'seq', 'predictor', 'reference', 'epoch']) {
    requireThat((key === 'epoch' ? tick(w[key]) : label(w[key])) &&
      id[key] === w[key] && expected[key] === w[key], 'source mismatch')
  }
  fields(id.processor, 'clock device')
  requireThat(same(id.processor, w.processor) && Object.values(w.processor).every(label))
  const now = w.as_of_ns
  requireThat(tick(now) && now === expected.as_of_ns, 'wrong decision')
  requireThat(Array.isArray(w.rows) && w.rows.length <= 4096)
  fields(id.streams, 'imu vision')
  requireThat(state.high && typeof state.high === 'object' && !Array.isArray(state.high))
  for (const [key, pair] of Object.entries(state.high)) {
    requireThat(Object.hasOwn(profiles, key) && Array.isArray(pair) && pair.length === 2 && pair.every(tick))
  }
  for (const [key, s] of Object.entries(id.streams)) {
    fields(s, 'clock device drift_ppm frame origin_ns units')
    requireThat(label(s.clock) && label(s.device) && tick(s.origin_ns) && Number.isFinite(s.drift_ppm) &&
      s.frame === 'world_xy' && same(s.units, profiles[key].units), 'unsupported source')
  }
  const seen = new Set()
  for (const r of w.rows) {
    fields(r, 'batch capture_anchors capture_ns clock device evidence_known_ns frame n predictor_visible_ns processor_anchors ready_ns received_ns segment source_ns stream units upstream_visible_ns values')
    requireThat(typeof r.stream === 'string' && Object.hasOwn(profiles, r.stream))
    const s = id.streams[r.stream]
    requireThat(s.clock === r.clock && s.device === r.device && s.frame === r.frame && same(s.units, r.units))
    fields(r.values, Object.keys(s.units).join(' '))
    requireThat(Object.values(r.values).every(Number.isFinite) && anchors(r.capture_anchors) && anchors(r.processor_anchors))
    const key = r.stream + '/' + r.n
    const high = state.high[r.stream]
    requireThat([r.n,r.batch,r.segment,r.source_ns,r.received_ns,r.evidence_known_ns,r.predictor_visible_ns].every(tick) &&
      r.batch > 0 && r.segment > 0 && r.segment <= index && high && r.n <= high[0] && r.source_ns <= high[1] &&
      !seen.has(key), 'missing delivery or invalid sequence')
    seen.add(key)
    const {capture_ns: c, ready_ns: p, upstream_visible_ns: u} = r
    requireThat(interval(c) && interval(p) && interval(u) &&
      c[1] <= r.received_ns && r.received_ns <= p[0] &&
      p[0] <= u[0] && p[1] <= u[1] && u[1] <= Math.min(r.evidence_known_ns, r.predictor_visible_ns) &&
      Math.max(r.evidence_known_ns, r.predictor_visible_ns) <= now &&
      now - c[0] <= profiles[r.stream].ttl, 'uncertain order, expired or future feature')
  }
  // Emit only after the entire cut passes. Never reinterpret a later cut at an earlier time.
  const window = {...w, schema: 'kinet.replay-pair/1', checkpoint_sha256: expected.sha256,
    rows: w.rows.map(r => ({...r, delivery_evidence_ns: Math.max(r.evidence_known_ns, r.predictor_visible_ns)}))
      .sort((a,b) => a.delivery_evidence_ns - b.delivery_evidence_ns || (a.stream === b.stream ? a.n - b.n : a.stream < b.stream ? -1 : 1))}
  return {state, window}
}

export function replay(bytes, expected) {
  return checked(bytes, expected).window
}

const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const receiptSchema = 'kinet.replay-receipt/1'

// A receipt confirms validation only. Callers commit it with their own output.
export function advance(bytes, expected, prior = null) {
  const {state, window} = checked(bytes, expected)
  const receipt = {schema: receiptSchema, index: state.index, as_of_ns: window.as_of_ns,
    identity: state.identity, high: state.high, checkpoint_sha256: expected.sha256,
    previous: state.previous, inbox_receipt: state.receipt, proof_sha256: state.proof_sha256,
    count: window.rows.length}
  const result = {schema: 'kinet.replay-step/1', status: 'accepted', receipt, window}
  if (prior === null) {
    requireThat(state.index === 1, 'gap')
    return result
  }
  fields(prior, 'bytes sha256')
  requireThat(Buffer.isBuffer(prior.bytes) && prior.bytes.length <= 65536 && pin(prior.sha256) &&
    hash(prior.bytes) === prior.sha256, 'cursor digest mismatch')
  const last = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(prior.bytes))
  fields(last, Object.keys(receipt).join(' '))
  requireThat(last.schema === receiptSchema && tick(last.index) && last.index > 0 &&
    tick(last.as_of_ns) && pin(last.checkpoint_sha256) && pin(last.inbox_receipt) &&
    pin(last.proof_sha256) && tick(last.count) && last.count <= 4096 &&
    (last.index === 1 ? last.previous === null : pin(last.previous)), 'invalid cursor')
  requireThat(same(last.identity, state.identity), 'source mismatch')
  if (state.index === last.index) {
    requireThat(same(receipt, last), 'conflicting replay')
    return {...result, status: 'duplicate', window: null}
  }
  requireThat(state.index > last.index, 'late')
  requireThat(state.index === last.index + 1, 'gap')
  requireThat(last.checkpoint_sha256 === state.previous && window.as_of_ns > last.as_of_ns,
    'broken chain')
  requireThat(last.high && typeof last.high === 'object' && !Array.isArray(last.high))
  for (const [stream, old] of Object.entries(last.high)) {
    const next = state.high[stream]
    requireThat(Object.hasOwn(profiles, stream) && Array.isArray(old) && old.length === 2 &&
      old.every(tick) && next && (same(old, next) || (next[0] > old[0] && next[1] > old[1])),
      'source reset')
  }
  for (const row of window.rows) {
    const old = last.high[row.stream]
    if (row.segment === state.index) {
      requireThat(row.predictor_visible_ns > last.as_of_ns &&
        (!old || (row.n > old[0] && row.source_ns > old[1])), 'backdated delivery')
    } else {
      requireThat(old && row.n <= old[0] && row.source_ns <= old[1] &&
        row.delivery_evidence_ns <= last.as_of_ns, 'invalid carry')
    }
  }
  return result
}

export function readFile(path, bound = limit) {
  const fd = openSync(path, 'r')
  try {
    const stat = fstatSync(fd)
    requireThat(stat.isFile() && stat.size <= bound)
    const data = Buffer.alloc(stat.size)
    let pos = 0
    while (pos < data.length) {
      const n = readSync(fd, data, pos, data.length - pos, null)
      requireThat(n > 0)
      pos += n
    }
    requireThat(fstatSync(fd).size === pos)
    return data
  } finally {
    closeSync(fd)
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    const step = process.argv[2] === '--advance'
    const args = process.argv.slice(step ? 3 : 2)
    const [path, sha256, run_id, seq, predictor, reference, epoch, cut, cursor, digest] = args
    requireThat((args.length === 8 || (step && args.length === 10)) && [epoch, cut].every(x => /^(0|[1-9][0-9]*)$/.test(x)),
      'expected FILE SHA256 RUN SEQ PREDICTOR REFERENCE EPOCH AS_OF_NS')
    const expected = {sha256, run_id, seq, predictor, reference, epoch: Number(epoch), as_of_ns: Number(cut)}
    const prior = args.length === 10 ? {bytes: readFile(cursor, 65536), sha256: digest} : null
    const result = step ? advance(readFile(path), expected, prior) : replay(readFile(path), expected)
    console.log(JSON.stringify(result))
  } catch {
    console.error('Rejected checkpoint. Check digest, source, decision, sequence and prior receipt.')
    process.exitCode = 1
  }
}
