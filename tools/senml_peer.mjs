// Offline interoperability check. Only the test runner invokes Kinet.
// The encoder and reader use Node built-ins, without Python or Kinet imports.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync, realpathSync} from "node:fs";
import {dirname, join, sep} from "node:path";
import {fileURLToPath} from "node:url";
import {spawnSync} from "node:child_process";

// Independently decode the known numeric fields used by these fixtures.
// Preserve JSON numeric lexemes, then use fixed-point BigInt arithmetic.
const scale = 10n ** 24n, ns = 10n ** 15n;
function fixed(s) {
  const [mantissa, power="0"] = s.toLowerCase().split("e");
  const [whole, fraction=""] = mantissa.split(".");
  const places = 24 + Number(power) - fraction.length;
  assert.ok(places >= 0 && places <= 48);
  return BigInt(whole + fraction) * 10n ** BigInt(places);
}

function decode(bytes, standalone=false) {
  const pack = JSON.parse(bytes.toString("utf8"), (_, v, c) =>
    typeof v === "number" ? fixed(c.source) : v);
  assert.ok(Array.isArray(pack) && pack.length);
  let prefix="", baseTime=0n, baseValue=0n, unit="";
  return pack.map(r => {
    if (standalone) assert.deepEqual(Object.keys(r).sort(), ["bt","n","t","u","v"]);
    if ("bver" in r) assert.equal(r.bver, 10n*scale);
    if ("bn" in r) prefix = r.bn;
    if ("bt" in r) baseTime = r.bt;
    if ("bv" in r) baseValue = r.bv;
    if ("bu" in r) unit = r.bu;
    const name = prefix + (r.n ?? "");
    const time = baseTime + (r.t ?? 0n);
    const u = r.u ?? unit;
    assert.match(name, /^[a-zA-Z0-9][a-zA-Z0-9:._/-]*$/);
    assert.ok(u === "Cel" || u === "%RH" || u === "m/s2");
    assert.equal(time % ns, 0n);
    assert.ok(time / ns >= 268435456000000000n && time / ns <= 9223372036854775807n);
    return [name, u, time / ns, baseValue+r.v];
  });
}

function decimal(value, digits) {
  const sign = value < 0n ? "-" : "";
  const s = (value < 0n ? -value : value).toString().padStart(digits+1, "0");
  return sign + s.slice(0, -digits) + "." + s.slice(-digits);
}

// Independent encoding: absolute decimal t without bt or per-pack inheritance.
function encode(rows) {
  return "[" + rows.map(([name, unit, time, value]) =>
    '{"n":'+JSON.stringify(name)+',"u":'+JSON.stringify(unit)+',"t":'+
    decimal(time, 9)+',"v":'+decimal(value, 24)+'}').join(",") + "]";
}

const origin = 1735689600000000000n;
const sample = `[
 {"bver":10,"bn":"zone:","bt":1735689600.000000001,"bv":20,"bu":"Cel","n":"air","v":1.25},
 {"n":"x","u":"m/s2","bv":0,"t":1e-9,"v":-0.375},
 {"n":"air","bt":1735689601.000000003,"t":-1,"v":21.125},
 {"bn":"bench:","bu":"m/s2","bt":1735689600,"n":"a","t":4e-9,"v":1e-24},
 {"bn":"bench:b","t":5e-9,"v":1.25}
]`;
const expected = [
  ["zone:air","Cel",origin+1n,2125n*scale/100n],
  ["zone:x","m/s2",origin+2n,-375n*scale/1000n],
  ["zone:air","Cel",origin+3n,21125n*scale/1000n],
  ["bench:a","m/s2",origin+4n,1n],
  ["bench:b","m/s2",origin+5n,125n*scale/100n],
];
assert.deepEqual(decode(sample), expected);
const root = realpathSync(join(dirname(fileURLToPath(import.meta.url)), ".."));
const work = realpathSync(join(root, ".work"));
const [python, input] = process.argv.slice(2);
const app = realpathSync(input);
assert.ok(work.startsWith(root+sep) && app.startsWith(work+sep) && app.endsWith(".pyz"));
const folder = mkdtempSync(join(work, "senml peer "));
const file = name => join(folder, name);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

function run(args, fail=false) {
  const p = spawnSync(python, ["-I","-S","-B","-X","utf8",...args], {
    cwd: root, timeout: 30000, encoding:"utf8", windowsHide:true
  });
  assert.equal(p.status, fail ? 2 : 0, p.error?.message ?? p.stderr);
  if (fail) assert.equal(p.stdout, "");
  return p.stdout;
}

function save(name, text) {
  writeFileSync(file(name), text, {flag:"wx"});
  return file(name);
}

function normalize(name, source, truth) {
  const out = file(name+".out");
  run([app,"senml","export",source,"-o",out]);
  const bytes = readFileSync(out);
  assert.deepEqual(decode(bytes, true), truth);
  return bytes;
}

try {
  // Node -> installed Kinet -> Node, with independent values and two encodings.
  const src = save("compact", sample);
  const canonical = normalize("first",src,expected);
  const again = normalize("second",save("absolute",encode(expected)),expected);
  assert.deepEqual(decode(canonical),decode(again));

  // Kinet fixture -> Kinet CLI -> Node -> installed Kinet, preserving all twelve.
  run([join(root,"examples","room.py"),file("room")]);
  const room = file("room/room.json");
  const truth = decode(readFileSync(room));
  const outgoing = normalize("room", room, truth);
  assert.equal(truth.length, 12);
  assert.deepEqual(truth.slice(-2), [
    ["room:humidity","%RH",origin+40000000n,4725n*scale/100n],
    ["room:humidity","%RH",origin+520000000n,47375n*scale/1000n]
  ]);
  normalize("back", save("returned",encode(decode(outgoing))), truth);

  // The receiver only sees the two measurements that arrived by +10 ns.
  function window(name, raw, timing, pin, fail=false) {
    const out = file(name+".out");
    run([app,"senml","window",save(name+".pack",raw),"--timing",save(name+".log",timing),
         "--timing-sha256",pin,"--as-of-ns",String(origin+10n),"-o",out], fail);
    if (fail) return assert.equal(existsSync(out),false);
    const bytes = readFileSync(out);
    assert.deepEqual(decode(bytes,true),[expected[1], expected[0]]);
    return bytes;
  }
  function evidence(raw) {
    const stamp = t => String(origin+BigInt(t));
    return JSON.stringify({schema:"kinet.senml-timing/1",source_sha256:sha(raw),
      clock:"posix",origin_ns:String(origin),predictor:"desk",
      records:[[1,stamp(5),stamp(10)],[1,stamp(6),stamp(9)],[2,stamp(7),stamp(11)],
               [1,stamp(8),null],[1,stamp(8),stamp(15)]]});
  }
  const timing = evidence(sample);
  const limited = window("early",sample,timing,sha(timing));
  const changed = sample.replace("21.125","99.875").replace("1e-24","7.5");
  const changedLog = evidence(changed);
  assert.deepEqual(window("changed",changed,changedLog,sha(changedLog)),limited);
  window("stale",changed,timing,sha(timing),true);
  const moved = JSON.parse(timing);
  moved.records[2][2] = String(origin+9n);
  window("substituted",sample,JSON.stringify(moved),sha(timing),true);
  window("truncated",sample.slice(0,-1),timing,sha(timing),true);
  console.log(JSON.stringify({node:process.version,build:sha(readFileSync(app)),peer:expected.length,
    room:truth.length,window:sha(limited),visible:2,rejected:3}));
} finally {
  assert.ok(dirname(folder) === work && realpathSync(folder) === folder);
  rmSync(folder,{recursive:true});
}
