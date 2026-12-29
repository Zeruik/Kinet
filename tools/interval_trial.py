"""Cross-check a 125 Hz IMU against a 40 Hz synthetic coordinate stream."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.roll_trial import MS, local, segment, digest, raw
from tools.interval_pair import match

PIN = "43703efc67dcae50fb9a82411450f404a94b910cd47a2eb372961c6ababae7a6"
PY = [sys.executable, "-I", "-S", "-B"]


def signals(start, previous, variant):
    batch, proof = segment(start, 200, previous)
    batch.update(run_id="bench", deliveries=[])
    proof.update(run_id="bench", receipts=[])
    for stream, period, delay in (("imu", 8, 4), ("vision", 25, 15)):
        for t in range(start, start + 200, period):
            n = (t - 5000) // period
            values = (dict(ax=n/100, ay=-0.25) if stream == "imu"
                      else dict(cx=n/10, cy=0.125))
            if variant == "future" and stream == "imu" and n == 47:
                values["ax"] = 7
            packet = dict(stream=stream, n=n, seq="first", source_ns=local(stream, t),
                          received_ns=(t+1)*MS, flags=[], values=values)
            batch["deliveries"].append([(t+delay)*MS, packet])
            known = (t+delay)*MS
            if stream == "imu" and n == 22:
                known = {"unknown": None, "late": 5200*MS+1}.get(variant, 5199*MS)
            if variant == "gap" and stream == "vision":
                continue
            proof["receipts"].append(dict(stream=stream, n=n, epoch=0,
                ready_ns=local("processor", t+2), visible_ns=local("processor", t+3), known_ns=known))
    batch["deliveries"].sort(key=lambda pair: pair[0])
    return batch, proof


def run(dest, app):
    if digest(app.read_bytes()) != PIN:
        raise ValueError("Expected the published Kinet 0.8.0 PYZ")
    dest.mkdir()

    def cli(*args, data=None):
        return json.loads(subprocess.check_output([*PY, app, *args], input=data, timeout=30))

    def invoke(cmd, fail=False):
        p = subprocess.run(cmd, capture_output=True, timeout=30)
        if fail:
            assert p.returncode and not p.stdout
            return
        assert not p.returncode, p.stderr
        return p.stdout

    def snapshot():
        return {f: digest(f.read_bytes()) for f in dest.rglob("*") if f.is_file()}

    cuts = {}
    originals = {}
    for variant in ("clean", "future", "unknown", "late", "gap"):
        root = dest / variant
        root.mkdir()
        catalog = dict(schema="kinet.clock-catalog/1", seq="first", predictor="pose", epoch=0, segments=[])
        previous = pin = None
        for i in range(2 if variant in ("clean", "future") else 1):
            box = root / f"box-{i:04d}"
            proof = root / f"proof-{i:04d}.json"
            state = root / f"cut-{i}"
            manifest = root / f"catalog-{i}.json"
            batch, doc = signals(5000+i*200, pin, variant)
            cli("inbox", "init", box)
            ack = cli("inbox", "stream", box, data=raw(batch))
            doc["receipt"] = ack["receipt"]
            proof.write_bytes(raw(doc))
            now = batch["as_of_ns"]
            args = ["clock", "roll", box, "--receipt", ack["receipt"], "--seq", "first",
                    "--epoch", "0", "--predictor", "pose", "--as-of-ns", str(now),
                    "--evidence", proof, "--evidence-sha256", digest(raw(doc)), "--checkpoint", state]
            if previous:
                args.extend(["--previous", previous, "--previous-sha256", pin])
            pin = cli(*args)["checkpoint_sha256"]
            previous = state
            catalog["segments"].append(dict(receipt=ack["receipt"], as_of_ns=now,
                                            proof_sha256=digest(raw(doc)), checkpoint_sha256=pin))
            manifest.write_bytes(raw(catalog))
            cuts[variant, i] = (root, manifest, digest(raw(catalog)), state, pin, now)
            for f, h in snapshot().items():
                originals.setdefault(f, h)

    def compare(variant, i, tol, status):
        root, manifest, seal, state, pin, now = cuts[variant, i]
        python = [*PY, ROOT / "tools/interval_pair.py", root, manifest, seal, str(now), str(tol)]
        node = ["node", ROOT / "tools/interval_pair.mjs", state, pin, "bench", "first", "pose",
                "trial-host", "0", str(now), str(tol)]
        want = match(root, manifest.read_bytes(), catalog_sha256=seal, as_of_ns=now, max_skew_ns=tol)
        p, n = invoke(python), invoke(node)
        assert json.loads(p) == want == json.loads(n)
        assert want["status"] == status and bool(want["pair"]) == (status == "matched"), want
        if not want["pair"]:
            assert b'"values"' not in n
        print(variant, i, tol, status, want["candidate"], want["skew_ns"], want["latest_skew_ns"])
        return (p, n), want, python, node

    early, result, py, js = compare("clean", 0, 2*MS, "matched")
    assert digest(early[0]) == "12743f5e52674fcde99b7b53c25f4fc97e80d4e0281024255c5a30ba5003b26c"
    assert digest(early[1]) == "6cd116454316a23d9e865abc084b5d16ba7b30eb58549074dbe9b8f74e74eaf2"
    assert result["candidate"] == {"imu": 22, "vision": 7}
    assert result["pair"]["imu"]["evidence_known_ns"] == 5199*MS
    assert result["latest_skew_ns"][0] > 2*MS
    low, high = result["skew_ns"]
    assert low < MS < high
    for limit, status in ((high, "matched"), (high-1, "uncertain"), (MS, "uncertain"),
                          (low, "uncertain"), (low-1, "outside")):
        compare("clean", 0, limit, status)
    for variant in ("unknown", "late"):
        _, other, _, _ = compare(variant, 0, 2*MS, "outside")
        assert other["candidate"]["imu"] != 22
        fallback = compare(variant, 0, 8*MS, "matched")[1]
        assert fallback["pair"]["imu"]["n"] == 21
    compare("gap", 0, 2*MS, "missing_confirmed")
    assert compare("future", 0, 2*MS, "matched")[0] == early
    normal = compare("clean", 1, 2*MS, "matched")[1]
    changed = compare("future", 1, 2*MS, "matched")[1]
    assert normal["pair"]["imu"]["values"]["ax"] != changed["pair"]["imu"]["values"]["ax"]
    for cmd, pos, bad in ((py, -3, "0"*64), (py, -2, "5199999999"), (js, 4, "fork"),
                          (js, 3, "0"*64), (js, -1, "-1"), (js, -2, "5200000001")):
        broken = cmd.copy()
        broken[pos] = bad
        invoke(broken, fail=True)
    for key in ("units", "frame", "evidence_known_ns", "predictor_visible_ns"):
        bad = json.loads(js[2].read_bytes())
        chosen = next(r for r in bad["window"]["rows"] if r["stream"] == "imu" and r["n"] == 22)
        chosen[key] = {"units": {"ax": "g", "ay": "g"}, "frame": "other",
                       "evidence_known_ns": 5200*MS+1, "predictor_visible_ns": None}[key]
        # Re-pin deliberately malformed inputs to exercise semantic checks.
        file = dest / ("bad-" + key)
        file.write_bytes(raw(bad))
        malformed = js.copy()
        malformed[2:4] = [file, digest(raw(bad))]
        invoke(malformed, fail=True)
    assert all(digest(f.read_bytes()) == h for f, h in originals.items())
    print("catalog", py[-3], "checkpoint", js[3])
    print("early SHA256", *map(digest, early), "unchanged", len(originals), flush=True)


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
