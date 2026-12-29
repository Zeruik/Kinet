"""Separate CLI, SDK, fixed oracle and published 0.10.0 exchange checks."""
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observations import analyze, encode, sha

PIN = "b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa"
OLD = "eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d"
CLI = ROOT/"tools/observations.py"


def call(*args, reject=False):
    p = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", *args],
                       capture_output=True, timeout=30)
    if reject:
        assert p.returncode and b"Traceback" not in p.stderr
        return
    assert not p.returncode, p.stderr
    return json.loads(p.stdout)


def sdk(raw, config):
    return analyze(raw, config, data_sha256=sha(raw), map_sha256=sha(config))


def trial(root, archive):
    root.mkdir()
    src, out = root/"input", root/"review"
    pins = call(CLI, "demo", src)
    csv, mapping = src/"observations.csv", src/"mapping.json"
    raw, cfg = csv.read_bytes(), mapping.read_bytes()
    assert pins == {csv.name:sha(raw), mapping.name:sha(cfg)}
    args = (CLI, "review", csv, mapping, sha(raw), sha(cfg))
    hashes = call(*args, out)
    report, features = sdk(raw, cfg)
    assert report["features_sha256"] == hashes["features.jsonl"]
    assert encode(report) == (out/"quality.json").read_bytes()
    assert b"".join(map(encode,features)) == (out/"features.jsonl").read_bytes()
    # Hand-computed oracle in reference time, including West's held sample.
    assert [(r["group"],r["decision_ms"],r["temperature_Cel"],r["humidity_pct"]) for r in features] == [
        ("East",250,"20","40"), ("East",750,"20.1","40"), ("East",1750,"20.3","41"),
        ("East",2750,"20.5","42"), ("East",3250,"20.6","43"), ("East",3750,"20.7","43"),
        ("West",1250,"20.2","41"), ("West",1750,"20.2","41"), ("West",2750,"20.5","42")]
    east, west, spare = report["groups"]
    assert spare["counts"] == {"missing":8} and spare["records"]["Meter"] == 0
    assert {i["issue"] for i in west["issues"]} == {
        "unknown_availability","unknown_confirmation","clock_regression","bad_timestamp","unit_mismatch"}
    assert east["decisions"][2]["skew_ms"] == [495,525]
    assert east["decisions"][2]["outcome"] == "uncertain"
    late = east["decisions"][4]["sources"]["humidity"]
    assert late["state"] == "late_confirmation" and late["confirmed_ms"] == 2650 and "value" not in late
    for gap, status in [(494,"outside"),(495,"uncertain"),(525,"matched")]:
        changed = encode(dict(json.loads(cfg),max_skew_ms=gap))
        assert sdk(raw,changed)[0]["groups"][0]["decisions"][2]["outcome"] == status
    for cutoff, status in [(2119,"not_ready"),(2649,"late_confirmation"),(2650,"ok")]:
        changed = encode(dict(json.loads(cfg),decisions_ms=[cutoff]))
        assert sdk(raw,changed)[0]["groups"][0]["decisions"][0]["sources"]["humidity"]["state"] == status
    future = raw.replace(b"fraction,0.42",b"fraction,0.97",1)
    _, alt = sdk(future,cfg)
    early = lambda f: b"".join(encode(r) for r in f if r["decision_ms"] < 2650)
    assert early(alt) == early(features) and alt[3]["humidity_pct"] == "97"
    unknown = raw.replace(b"fraction,0.40,40,120,\n",b"fraction,0.99,40,120,\n")
    assert unknown != raw and features == sdk(unknown,cfg)[1]
    call(*args,out,reject=True)
    denied = root/"refused"
    call(*args[:-1],"0"*64,denied,reject=True)
    call(*args[:4],"0"*64,args[-1],denied,reject=True)
    for bad, spec in [(raw+raw.splitlines()[1],cfg),(raw.replace(b"Probe",b"Foreign",1),cfg),
                      (raw,cfg.replace(b'"tick_unit":"s"',b'"tick_unit":"us"')),
                      (raw,b'{"schema":"x",'+cfg[1:]),(raw[:-10],cfg)]:
        try:
            sdk(bad,spec)
        except ValueError:
            continue
        raise AssertionError("malformed input accepted")
    assert not denied.exists()
    assert sha(archive.read_bytes()) == PIN
    old = root/"exchange.pyz"
    with zipfile.ZipFile(archive) as z:
        old.write_bytes(z.read(old.name))
    previous = call(old,"verify",ROOT/"examples/exchange/walk",OLD)
    assert previous["windows"] == 12 and len(previous["features"]) == 9
    wrong = root/"wrong"
    wrong.mkdir()
    (wrong/"manifest.json").write_bytes(cfg)
    (wrong/"decisions.csv").write_bytes(raw)
    call(old,"verify",wrong,sha(cfg),reject=True)
    assert csv.read_bytes() == raw and mapping.read_bytes() == cfg
    assert hashes == {p.name:sha(p.read_bytes()) for p in out.iterdir()}
    print("Climate verified 6/8 3/8 0/8, old 9/12, feature SHA256",hashes["features.jsonl"])


if __name__ == "__main__":
    trial(*map(Path,sys.argv[1:]))
