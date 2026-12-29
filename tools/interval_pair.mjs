// Standalone consumer. Use the original replay gate before pairing.
import {replay, readFile} from './replay.mjs'
import {realpathSync} from 'node:fs'
import {pathToFileURL} from 'node:url'

export function match(bytes, expected, tolerance) {
  if (!Number.isSafeInteger(tolerance) || tolerance < 0) throw new Error('invalid tolerance')
  return selectPair(replay(bytes, expected), tolerance)
}

// Internal selection over rows that have already passed replay validation.
export function selectPair(w, tolerance) {
  const {run_id, seq, reference, epoch, predictor, as_of_ns, checkpoint_sha256} = w
  const report = {schema: 'kinet.interval-pair/1', run_id, seq, reference, epoch, predictor,
    as_of_ns, checkpoint_sha256, max_skew_ns: tolerance, counts: {imu: 0, vision: 0},
    status: 'missing_confirmed', skew_ns: null, latest_skew_ns: null, candidate: null, pair: null}
  const newest = {}
  for (const row of w.rows) {
    report.counts[row.stream]++
    if (!newest[row.stream] || row.n > newest[row.stream].n) newest[row.stream] = row
  }
  if (!newest.vision || !newest.imu) return report
  const [start, end] = newest.vision.capture_ns
  let best = null
  for (const row of w.rows) {
    if (row.stream !== 'imu') continue
    const [low, high] = row.capture_ns
    const min = high < start ? start-high : low > end ? low-end : 0
    const max = Math.max(Math.abs(low-end), Math.abs(high-start))
    const rank = max <= tolerance ? 0 : min <= tolerance ? 1 : 2
    if (row === newest.imu) report.latest_skew_ns = [min, max]
    if (!best || rank < best.rank || (rank === best.rank &&
        (max < best.max || (max === best.max && row.n > best.row.n)))) {
      best = {rank, min, max, row}
    }
  }
  report.skew_ns = [best.min, best.max]
  report.candidate = {imu: best.row.n, vision: newest.vision.n}
  report.status = ['matched', 'uncertain', 'outside'][best.rank]
  if (best.rank === 0) {
    const original = ({delivery_evidence_ns, ...rest}) => rest
    report.pair = {imu: original(best.row), vision: original(newest.vision)}
  }
  return report
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    const [file, sha256, run_id, seq, predictor, reference, epoch, cut, limit] = process.argv.slice(2)
    if (process.argv.length !== 11 || ![epoch, cut, limit].every(x => /^(0|[1-9][0-9]*)$/.test(x))) {
      throw new Error()
    }
    const result = match(readFile(file), {sha256, run_id, seq, predictor, reference,
      epoch: Number(epoch), as_of_ns: Number(cut)}, Number(limit))
    console.log(JSON.stringify(result))
  } catch {
    console.error('Check FILE PIN RUN SEQ PREDICTOR REFERENCE EPOCH DECISION_NS MAX_SKEW_NS')
    process.exitCode = 1
  }
}
