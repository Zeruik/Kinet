"""Exercise the independent JS reader with the pinned 0.7.0 producer."""
from pathlib import Path
import json
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.roll_trial import segment, raw, digest, MS

OLD = "dd1723c4fef3ef70b2b4ac05cf5ba17f38060b744ce1bb3daaab2035564af31b"
JS = ROOT / "tools/replay.mjs"


def run(dest, app):
    assert digest(app.read_bytes()) == OLD
    dest.mkdir()
    def cli(*args, data=None):
        return json.loads(subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", app, *args], input=data, timeout=30))

    def consume(file, pin, time, *, source="corridor", reject=False):
        p = subprocess.run(["node", JS, file, pin, source, "first", "pose", "trial-host", "0", str(time)],
                           capture_output=True, timeout=30)
        if reject:
            assert p.returncode == 1 and not p.stdout and b"Rejected" in p.stderr
            return
        assert p.returncode == 0, p.stderr
        return p.stdout

    snapshots = {}
    outputs = []
    for branch in ("original", "changed"):
        root = dest / branch
        root.mkdir()
        previous = pin = None
        cuts = []
        for i, (start, duration) in enumerate(((3000, 200), (3200, 40), (3240, 0))):
            batch, evidence = segment(start, duration, pin)
            if i == 0:
                # Delay knowledge beyond actual delivery for one packet. Remove another proof.
                evidence["receipts"] = [r for r in evidence["receipts"]
                                        if (r["stream"], r["n"]) != ("imu", 38)]
                for r in evidence["receipts"]:
                    if (r["stream"], r["n"]) == ("imu", 37):
                        r["known_ns"] += 6 * MS
            if i == 1 and branch == "changed":
                batch["deliveries"][1][1]["values"]["ax"] = 99
            if not duration:
                batch["as_of_ns"] += 200 * MS
            box, proof, state = (root / f"{kind}-{i}" for kind in ("box", "proof", "state"))
            cli("inbox", "init", box)
            ack = cli("inbox", "stream", box, data=raw(batch))
            evidence["receipt"] = ack["receipt"]
            proof.write_bytes(raw(evidence))
            now = ack["as_of_ns"]
            args = ["clock", "roll", box, "--receipt", ack["receipt"], "--seq", "first",
                    "--epoch", "0", "--predictor", "pose", "--as-of-ns", str(now),
                    "--evidence", proof, "--evidence-sha256", digest(proof.read_bytes()),
                    "--checkpoint", state]
            if previous:
                args.extend(["--previous", previous, "--previous-sha256", pin])
            pin = cli(*args)["checkpoint_sha256"]
            previous = state
            for f in root.rglob("*"):
                if f.is_file():
                    snapshots.setdefault(f, digest(f.read_bytes()))
            out = consume(state, pin, now)
            rows = json.loads(out)["rows"]
            original = json.loads(state.read_bytes())["window"]["rows"]
            expected = [dict(r, delivery_evidence_ns=max(r["predictor_visible_ns"], r["evidence_known_ns"]))
                        for r in original]
            assert rows == sorted(expected, key=lambda r: (r["delivery_evidence_ns"], r["stream"], r["n"]))
            if i == 0:
                assert not any(r["stream"] == "imu" and r["n"] == 38 for r in rows)
                assert any(r["delivery_evidence_ns"] > r["predictor_visible_ns"] for r in rows)
            assert bool(rows) == bool(duration)
            print(branch, now, pin, len(rows), digest(out), flush=True)
            cuts.append(out)
        outputs.append(cuts)
    assert outputs[0][0] == outputs[1][0] and outputs[0][1] != outputs[1][1]
    source = dest / "original/state-0"
    pin = digest(source.read_bytes())
    now = 3200 * MS
    consume(source, "0"*64, now, reject=True)
    consume(source, pin, now, source="different", reject=True)
    consume(source, pin, now-1, reject=True)
    for i, change in enumerate(({"predictor_visible_ns": None}, {"evidence_known_ns": now+1},
                                {"upstream_visible_ns": [now-1, now+1]}, {"source_ns": 2**53},
                                {"unsupported": 0}, {"units": {"ax": "g"}}, {})):
        state = json.loads(source.read_bytes())
        rows = state["window"]["rows"]
        if change:
            rows[-1].update(change)
        else:
            rows.append(rows[0])
        file = dest / f"invalid-{i}"
        file.write_bytes(raw(state))
        consume(file, digest(file.read_bytes()), now, reject=True)
    assert all(digest(f.read_bytes()) == h for f, h in snapshots.items())
    start = perf_counter()
    subprocess.run(["node", ROOT / "tools/replay_peer.mjs", source, pin], check=True, timeout=30)
    print("SDK process incl startup ms", round((perf_counter()-start)*1000, 2),
          "unchanged files", len(snapshots), "10 rejections")


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
