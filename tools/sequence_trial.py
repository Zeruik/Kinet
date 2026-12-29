"""Synthetic Kinet 0.7.0 CLI to Node CLI to Python validation receipts."""
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.replay_receipt import verify
from tools.replay_trial import OLD, JS
from tools.roll_trial import segment, raw, digest, MS
from kinet.clock_window import roll


def run(dest, app, *, fixture_only=False):
    if digest(app.read_bytes()) != OLD:
        raise ValueError("expected pinned 0.7.0")
    dest.mkdir()
    producer = [sys.executable, "-I", "-S", "-B", app]
    verifier = [sys.executable, "-I", "-S", "-B", ROOT / "tools/replay_receipt.py"]

    def cli(*args, data=None):
        return json.loads(subprocess.check_output([*producer, *args], input=data, timeout=30))

    def step(item, last=None, reject=False, source="corridor"):
        path, pin, now = item
        cmd = ["node", JS, "--advance", path, pin, source, "first", "pose", "trial-host", "0", str(now)]
        if last:
            cmd.extend(last)
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if reject:
            assert result.returncode == 1 and not result.stdout and b"Rejected" in result.stderr
            return
        assert result.returncode == 0, result.stderr
        return result.stdout

    def cursor(path, item, response):
        state, pin, _ = item
        data = raw(json.loads(response)["receipt"])
        with path.open("xb") as f:
            f.write(data)
        saved = subprocess.check_output([*verifier, state, pin, path], timeout=30).decode().strip()
        assert saved == verify(state.read_bytes(), pin, data)
        return path, saved

    originals = {}
    chains = []
    for variant in ("base", "future"):
        root = dest / variant
        root.mkdir()
        prev = last = pin = None
        items, cursors, outputs = [], [], []
        for i, (start, duration) in enumerate(((3000, 200), (3200, 40), (3240, 0), (3440, 80))):
            box, proof, state = (root / f"{kind}-{i}" for kind in ("box", "proof", "state"))
            batch, doc = segment(start, duration, pin)
            if i == 0:
                doc["receipts"] = [r for r in doc["receipts"] if (r["stream"], r["n"]) != ("imu", 38)]
                for r in doc["receipts"]:
                    if (r["stream"], r["n"]) == ("imu", 37):
                        r["known_ns"] += 6 * MS
            if i == 1 and variant == "future":
                batch["deliveries"][1][1]["values"]["ax"] = 99
            if i == 2:
                batch["as_of_ns"] += 200 * MS
            cli("inbox", "init", box)
            ack = cli("inbox", "stream", box, data=raw(batch))
            now = ack["as_of_ns"]
            doc["receipt"] = ack["receipt"]
            proof.write_bytes(raw(doc))
            args = ["clock", "roll", box, "--receipt", ack["receipt"], "--seq", "first",
                    "--epoch", "0", "--predictor", "pose", "--as-of-ns", str(now),
                    "--evidence", proof, "--evidence-sha256", digest(raw(doc)), "--checkpoint", state]
            if prev:
                args.extend(["--previous", prev, "--previous-sha256", pin])
            trusted = cli(*args)["checkpoint_sha256"]
            if fixture_only:
                prev, pin = state, trusted
                continue
            for f in root.rglob("*"):
                if f.is_file():
                    originals.setdefault(f, digest(f.read_bytes()))
            window, rebuilt = roll(box, ack["receipt"], raw(doc), evidence_sha256=digest(raw(doc)),
                                   seq="first", predictor="pose", epoch=0, as_of_ns=now,
                                   previous=prev.read_bytes() if prev else None, previous_sha256=pin)
            assert digest(rebuilt) == trusted and rebuilt == state.read_bytes()
            item = (state, trusted, now)
            response = step(item, last)
            result = json.loads(response)
            assert result["status"] == "accepted" and result["receipt"]["index"] == i + 1
            expected = [dict(r, delivery_evidence_ns=max(r["predictor_visible_ns"], r["evidence_known_ns"]))
                        for r in window["rows"]]
            assert result["window"]["rows"] == sorted(expected, key=lambda r: (
                r["delivery_evidence_ns"], r["stream"], r["n"]))
            assert bool(expected) == bool(duration)
            last = cursor(root / f"ack-{i}", item, response)
            items.append(item)
            cursors.append(last)
            outputs.append(response)
            prev, pin = state, trusted
            print(variant, i+1, len(expected), digest(response), flush=True)
        chains.append((items, cursors, outputs))
    if fixture_only:
        return
    items, cursors, outputs = chains[0]
    other, foreign, changed = chains[1]
    assert outputs[0] == changed[0] and outputs[1] != changed[1]
    for i in (0, 2, 3):
        result = json.loads(step(items[i], cursors[i]))
        assert result["status"] == "duplicate" and result["window"] is None
        assert result["receipt"] == json.loads(outputs[i])["receipt"]
    for item, last in [(items[2], None), (items[2], cursors[0]), (items[0], cursors[1]),
                       (items[1], foreign[1]), (items[2], foreign[1]),
                       (items[2], (cursors[0][0], cursors[1][1])),
                       ((other[1][0], *items[1][1:]), cursors[0])]:
        step(item, last, reject=True)
    step(items[1], cursors[0], reject=True, source="other")
    for i, key in enumerate(("identity", "previous", "index", "window", "high")):
        state = json.loads(items[1][0].read_bytes())
        if key == "identity":
            state[key]["streams"]["imu"]["drift_ppm"] += 1
        elif key == "previous":
            state[key] = "0"*64
        elif key == "window":
            next(r for r in state[key]["rows"] if r["segment"] == 2)["predictor_visible_ns"] = items[0][2]
        elif key == "high":
            state[key]["imu"] = [0, 0]
        else:
            state[key] += 1
        bad = dest / f"invalid-{i}"
        bad.write_bytes(raw(state))
        step((bad, digest(raw(state)), items[1][2]), cursors[0], reject=True)
    try:
        verify(items[1][0].read_bytes(), items[1][1], foreign[1][0].read_bytes())
    except ValueError:
        pass
    else:
        raise AssertionError("cross-source receipt accepted")
    assert all(digest(f.read_bytes()) == h for f, h in originals.items())
    print("3 duplicate suppressions, 13 Node rejects, Python rejected wrong receipt, unchanged", len(originals))
    subprocess.run(["node", ROOT / "tools/sequence_peer.mjs", dest / "base", items[1][1], cursors[0][1]],
                   check=True, timeout=30)


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
