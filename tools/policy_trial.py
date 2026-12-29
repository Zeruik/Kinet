"""Compare four policies over the same 24 synthetic decision windows."""
from collections import Counter
import json
from math import ceil
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.interval_trial import signals, PIN, PY, MS, raw, digest, local
from tools.pair_policy import run, policy, VERSION
from kinet import clock_window, inbox

POLICIES = {name: policy(VERSION, skew*MS, age*MS, lead*MS) for name, skew, age, lead in (
    ("wide", 20, 35, 0), ("tight", 2, 35, 0), ("age", 20, 27, 0), ("lead", 20, 35, 5))}


def make(root, i, previous=None, changed=False):
    start = 5000 + i*200
    batch, doc = signals(start, previous, "gap" if i in (5, 14, 23) else "clean")
    phase = i % 8 - 4
    for delivery in batch["deliveries"]:
        packet = delivery[1]
        if packet["stream"] == "vision":
            t = 5000 + 25*packet["n"] - i%4
            packet.update(source_ns=local("vision", t), received_ns=(t+1)*MS)
            delivery[0] = (t+15)*MS
        if packet["stream"] == "imu":
            t = 5000 + 8*packet["n"] + phase
            packet.update(source_ns=local("imu", t), received_ns=(t+1)*MS)
            if changed:
                packet["values"]["ax"] += 1
    for delivery in batch["deliveries"]:
        if delivery[1]["stream"] == "imu":
            delivery[0] += phase*MS
    batch["deliveries"].sort(key=lambda pair: pair[0])
    for r in doc["receipts"]:
        if r["stream"] == "vision":
            t = 5000 + 25*r["n"] - i%4
            r.update(ready_ns=local("processor", t+2), visible_ns=local("processor", t+3),
                     known_ns=(t+15)*MS)
        if r["stream"] == "imu":
            t = 5000 + 8*r["n"] + phase
            r.update(ready_ns=local("processor", t+2), visible_ns=local("processor", t+3),
                     known_ns=(t+4)*MS)
            if r["n"] % 25 == 22:
                r["known_ns"] = [None, (start+200)*MS+1, (start+199)*MS][i//8] if i else (start+199)*MS
    n = 0 if previous is None else 1
    box = root / f"box-{n:04d}"
    inbox.create(box)
    doc["receipt"] = inbox.commit(box, batch)["receipt"]
    proof = raw(doc)
    (root / f"proof-{n:04d}.json").write_bytes(proof)
    now = batch["as_of_ns"]
    _, state = clock_window.roll(box, doc["receipt"], proof, evidence_sha256=digest(proof),
                                 seq="first", predictor="pose", epoch=0, as_of_ns=now,
                                 previous=(root/"cut0").read_bytes() if previous else None,
                                 previous_sha256=previous)
    (root / f"cut{n}").write_bytes(state)
    catalog = (json.loads((root/"catalog0").read_bytes()) if previous else
               dict(schema="kinet.clock-catalog/1", seq="first", predictor="pose", epoch=0, segments=[]))
    catalog["segments"].append(dict(receipt=doc["receipt"], as_of_ns=now, proof_sha256=digest(proof),
                                    checkpoint_sha256=digest(state)))
    (root / f"catalog{n}").write_bytes(raw(catalog))
    return now, digest(state)


def summary(records):
    assert len(records) == 24 and len({r["result"]["checkpoint_sha256"] for r in records}) == 24
    outcomes = Counter("filtered" if all(r["confirmed"].values()) and not all(r["result"]["counts"].values())
                       else r["result"]["status"] for r in records)
    vals = sorted(r["result"]["skew_ns"][1] for r in records if r["result"]["status"] == "matched")
    baseline = [r["result"]["latest_skew_ns"][1] for r in records if r["result"]["latest_skew_ns"]]
    return dict(total=len(records), confirmed=sum(all(r["confirmed"].values()) for r in records),
                eligible=len(baseline), usable=len(vals), outcomes=dict(outcomes),
                latest_usable=sum(v <= records[0]["policy"]["max_skew_ns"] for v in baseline),
                upper_ns=[vals[ceil(q*len(vals))-1] if vals else None for q in (.5, .95)])


def trial(dest, app):
    if digest(app.read_bytes()) != PIN:
        raise ValueError("expected public Kinet 0.8.0")
    dest.mkdir()
    cases = []
    for i in range(24):
        root = dest / str(i)
        root.mkdir()
        cases.append((root, *make(root, i)))
    fork = dest / "fork"
    fork.mkdir()
    make(fork, 0)
    a, b = cases[0][0], fork
    for root, changed in ((a, False), (b, True)):
        make(root, 1, cases[0][2], changed)
    def snapshot():
        return {p: digest(p.read_bytes()) for p in dest.rglob("*") if p.is_file() and p.suffix != ".out"}
    original = snapshot()
    jobs, by_policy = [], {}
    for name, rules in POLICIES.items():
        records = []
        for root, now, pin in cases:
            catalog = (root/"catalog0").read_bytes()
            record = root / (name+".out")
            ack = run(root, catalog, digest(catalog), now, rules, record)
            assert ack["checkpoint_sha256"] == pin
            records.append(json.loads(record.read_bytes()))
            jobs.append(dict(cut=str(root/"cut0"), record=str(record), expected=dict(sha256=pin,
                run_id="bench", seq="first", predictor="pose", reference="trial-host", epoch=0, as_of_ns=now),
                policy=rules, seal=digest(catalog), pin=ack["record_sha256"], outcome=ack["outcome"]))
        by_policy[name] = records
        stats = summary(records)
        print(name, json.dumps(stats, sort_keys=True), flush=True)
        assert stats["confirmed"] == 21
        assert (stats["eligible"], stats["usable"], stats["latest_usable"], stats["upper_ns"]) == {
            "wide": (21, 21, 17, [3233430, 7233811]),
            "tight": (21, 5, 0, [1233049, 1233429]),
            "age": (11, 11, 11, [7233811, 11234192]),
            "lead": (21, 21, 21, [5233810, 7233811]),
        }[name]
    for name in ("tight", "age", "lead"):
        assert any(x["result"]["pair"] != y["result"]["pair"]
                   for x, y in zip(by_policy["wide"], by_policy[name]))
    subprocess.run(["node", ROOT/"tools/policy_peer.mjs"], input=raw(jobs), check=True, timeout=40)
    for root in (a, b):
        for n in (0, 1):
            cat = (root/f"catalog{n}").read_bytes()
            run(root, cat, digest(cat), (5200+n*200)*MS, POLICIES["wide"], root/f"check{n}.out")
    assert (a/"check0.out").read_bytes() == (b/"check0.out").read_bytes()
    pair = lambda root: json.loads((root/"check1.out").read_bytes())["result"]["pair"]
    assert pair(a)["imu"]["values"] != pair(b)["imu"]["values"]
    # Original 0.8.0 CLI independently rebuilds the first cut from this archive.
    seal = jobs[0]["seal"]
    target = dest/"recovered.out"
    subprocess.run([*PY, app, "clock", "recover", a, "--catalog", a/"catalog0",
                    "--catalog-sha256", seal, "--as-of-ns", "5200000000", "--checkpoint", target],
                   check=True, timeout=30)
    assert target.read_bytes() == (a/"cut0").read_bytes()
    record = a/"wide.out"
    pin = digest(record.read_bytes())
    assert pin == "7d150b8bf4d271c8ce67045680b66d4425d26dff4c15f2c32658cb1e2a2bc44e"
    py = [*PY, ROOT/"tools/pair_policy.py", "save", a, a/"catalog0", seal, "5200000000",
          VERSION, "20000000", "35000000", "0", record]
    js = ["node", ROOT/"tools/pair_policy.mjs", a/"cut0", cases[0][2], "bench", "first",
          "pose", "trial-host", "0", "5200000000", VERSION, "20000000", "35000000", "0",
          seal, record, pin]
    def call(args, reject=False):
        p = subprocess.run(args, capture_output=True, timeout=30)
        if reject:
            assert p.returncode and not p.stdout
            return
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)
    assert call(py)["status"] == "duplicate"
    assert call(js) == json.loads(record.read_bytes())
    for cmd, offset in ((py, -5), (js, -7)):
        for i, value in enumerate(("unknown/2", "2000000", "27000000", "5000000")):
            bad = cmd.copy()
            bad[offset+i] = value
            call(bad, True)
    py[len(PY)+1] = "audit"
    assert call(py)["status"] == "verified"
    for idx in (3, -3, -1):
        bad = js.copy()
        bad[idx] = "0"*64
        call(bad, True)
    fake = json.loads(record.read_bytes())
    fake["result"]["pair"]["imu"]["values"]["ax"] += 1
    modified = dest/"modified.out"
    modified.write_bytes(raw(fake))
    call(js[:-2]+[modified, digest(raw(fake))], True)
    call(py[:-1]+[modified], True)
    assert digest(record.read_bytes()) == pin and snapshot() == original
    print("verified", len(jobs), "records, 13 rejects, unchanged", len(original), "first seal", seal,
          "cut", cases[0][2], "record", pin)


if __name__ == "__main__":
    trial(*(Path(p).resolve() for p in sys.argv[1:]))
