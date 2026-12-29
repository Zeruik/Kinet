"""Exercise offline portable slots, both real readers and fail-closed clock windows."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-S", "-B", "-X", "utf8"]
OLD = "d11d6bcceff3c85034aabda6f64c0c2a1f8e9deaea2b1509067b4c7096d75ee1"
PIN = "21d913a82a2611fddcf9088015ae7ec17f48d268408a660e48bc0d1c8bf716dc"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def trial(dest, old, dist):
    dest.mkdir()
    slots = dest / "双时钟 slots"
    recording = dest / "fixture" / "signals.json"
    proof = recording.with_name("first.json")
    output = dest / "window.json"
    subprocess.run([*PY, ROOT / "examples/clock_window.py", recording.parent], check=True)
    legacy = old.with_name("kinet-0.9.0-demo.zip")
    check(sha256(legacy.read_bytes()).hexdigest() ==
          "236b975fe3082d70e681b99a8abef3e843eb7e6d7311a5af4c78cebdab5c8129", "old demo mismatch")
    source = dest / "old demo"
    source.mkdir()
    with ZipFile(legacy) as z:
        for name in z.namelist():
            check(Path(name).name == name, "unexpected demo path")
            if name not in ("README.md", "LICENSE"):
                with (source / name).open("xb") as handle:
                    handle.write(z.read(name))
    snapshot = {f.name: sha256(f.read_bytes()).digest() for f in source.iterdir()}
    originals = recording.read_bytes(), proof.read_bytes()
    check(sha256(originals[1]).hexdigest() == PIN, "changed synthetic fixture")

    def manager(*args, fail=False, cancel=False):
        p = subprocess.run([*PY, ROOT / "tools/lifecycle.py", "--root", slots, *args],
                           input=b"n\n" if cancel else b"", capture_output=True, timeout=150)
        if fail:
            check(p.returncode in (1, 2) and not p.stdout, "expected rejection")
        elif cancel:
            check(p.returncode == 130, "expected cancelled installation")
        else:
            check(p.returncode == 0, p.stderr.decode("utf-8", "replace")[:300])
        return p.stdout

    run = ("run", "--")
    replay = (*run, "replay", recording, "--speed", "0", "--limit", "14")
    manager("install", old, "--sha256", OLD, "--activate")
    before = manager(*replay)
    check(len(before.splitlines()) == 14, "old reader incomplete")
    kept = slots / "data" / "retain.txt"
    kept.write_bytes(b"synthetic marker")
    new = ("install", dist / "kinet-0.10.0-portable.zip", "--checksums", dist / "SHA256SUMS")
    manager(*new, "--confirm", cancel=True)
    check(manager(*run, "--version").strip() == b"Kinet 0.9.0", "cancel changed active version")
    manager(*new, "--activate")
    check(manager(*run, "--version").strip() == b"Kinet 0.10.0", "candidate inactive")
    check(manager(*replay) == before, "replay changed across upgrade")
    manager("migrate", source, "--name", "retained")
    common = (recording, "--seq", "first", "--epoch", "0", "--predictor", "pose",
              "--as-of-ns", "2500000000", "--evidence-sha256", PIN)
    audit = json.loads(manager(*run, "clock", "audit", *common, "--evidence", proof))
    check(len(audit["rows"]) == 7 and audit["rows"][5]["visible_ns"] == [2499870000, 2500130000]
          and audit["rows"][5]["status"] == "uncertain_cutoff", "wrong cutoff")
    command = (*run, "clock", "window", *common, "-o", output, "--evidence")
    broken = dest / "partial.json"
    broken.write_bytes(originals[1][:-5])
    manager(*command, broken, fail=True)
    check(not output.exists(), "partial output")
    manager(*command, proof)
    result = output.read_bytes()
    check([(r["stream"], r["n"]) for r in json.loads(result)["rows"]] == [
        ("imu", 1), ("vision", 1)], "incorrect features")
    manager(*command, proof, fail=True)
    check(result == output.read_bytes(), "existing output overwritten")
    manager("rollback")
    check(manager(*run, "--version").strip() == b"Kinet 0.9.0", "rollback failed")
    check(manager(*replay) == before, "rollback replay differs")
    check(json.loads(manager(*run, "verify", "@data/retained"))["producer"] == "0.9.0",
          "old reader could not verify migrated demo")
    manager("uninstall", "0.10.0")
    manager("uninstall", "0.9.0", "--deactivate")
    check(kept.read_bytes() == b"synthetic marker", "user marker lost")
    check(originals == (recording.read_bytes(), proof.read_bytes()), "inputs changed")
    for folder in (source, slots / "data" / "retained"):
        check(snapshot == {f.name: sha256(f.read_bytes()).digest() for f in folder.iterdir()},
              "migration altered demo")
    print("old demo verified after rollback and retained after uninstall")
    print("clock trial passed, 14 replayed, 7 audited, 2 confirmed, window", sha256(result).hexdigest())


if __name__ == "__main__":
    trial(*(Path(p).resolve() for p in sys.argv[1:]))
