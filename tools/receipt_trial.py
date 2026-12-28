"""Matched receipt-on/off trial. Only writes new synthetic archives under .work."""
from pathlib import Path
import argparse
import json
import os
import platform
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kinet import archive, archive_store as store, core, synthetic


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run(cmd, directory, wire, enabled, cancel=False):
    path = directory / "log"
    directory.mkdir()
    command = cmd + ["ingest", str(path)] + (["--receipts"] if enabled else [])
    acks, delays = [], []
    start = time.perf_counter_ns()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        guard = threading.Timer(90, proc.kill)
        guard.start()
        try:
            for kind, data in wire:
                if cancel and kind == "end":
                    break
                if kind == "checkpoint" and not enabled:
                    continue
                if kind == "checkpoint":
                    t = time.perf_counter_ns()
                proc.stdin.write(data)
                proc.stdin.flush()
                if kind == "checkpoint":
                    ack = json.loads(proc.stdout.readline())
                    delays.append((time.perf_counter_ns() - t) / 1e6)
                    require(ack["id"] == len(acks)+1, "unexpected checkpoint")
                    acks.append(ack)
            output, err = proc.communicate()
        finally:
            guard.cancel()
    elapsed = (time.perf_counter_ns() - start) / 1e6
    if cancel:
        require(proc.returncode != 0 and b"Missing explicit run end" in err, "unexpected EOF outcome")
        restored = directory / "restored"
        t = time.perf_counter_ns()
        result = json.loads(subprocess.check_output(cmd + ["recover", str(path), "-o", str(restored)],
                                                    timeout=60))
        recovery = (time.perf_counter_ns() - t) / 1e6
        require(result["status"] == "recovered" and result["recovery"]["unknown_tail"], "tail")
        path = restored
    else:
        require(proc.returncode == 0 and json.loads(output)["status"] == "sealed", "seal failed")
        recovery = None
    result = archive.inspect(path, deep=True)
    if acks:
        for label, ack in (("first", acks[0]), ("last", acks[-1])):
            file = directory / (label + ".json")
            file.write_bytes(store.encode(ack))
            match = json.loads(subprocess.check_output(cmd + ["verify-receipt", str(path), str(file)],
                                                       timeout=60))
            require(match["verified_run_events"] == result["events"]
                    and match["run_sealed"] != cancel
                    and match["additional_run_events"] == result["events"] - ack["events"],
                    "reconciliation failed")
    return dict(receipts=enabled, cancelled=cancel, elapsed_ms=elapsed, recovery_cli_ms=recovery,
                retained=result["events"], confirmed=acks[-1]["events"] if acks else None,
                blocks=result["blocks"], bytes=sum(p.stat().st_size for p in path.iterdir()),
                checkpoint_ms=delays)


def trial(app, out):
    out.mkdir()
    cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(app), "archive"]
    data = synthetic.generate(seed=842, sequences=4, seconds=8)
    lines = list(archive.ndjson("lab", data))
    wire = [("begin", lines[0])]
    count = len(lines) - 2
    for pos in range(0, count, 128):
        wire.append(("batch", b"".join(lines[1+pos:1+min(pos+128, count)])))
        marker = dict(kind="checkpoint", schema="kinet.checkpoint/1", id=pos//128 + 1)
        wire.append(("checkpoint", store.encode(marker) + b"\n"))
    wire.append(("end", lines[-1]))
    samples = []
    for i, enabled in enumerate([False, True, True, False, False, True]):
        folder = out / str(i)
        sample = run(cmd, folder, wire, enabled, cancel=i >= 4)
        if i < 4:
            require(archive.read(folder / "log", "lab") == data, "recording mismatch")
        else:
            rows = []
            for seq in sorted({p["seq"] for p in data["events"]}):
                if any(s["seq"] == seq for s in archive.run_info(folder / "restored", "lab")["sequences"]):
                    rows.extend(archive.query(folder / "restored", "lab", seq, 0, 2**63-1))
            require(rows == sorted(core.events(data), key=core._arrival)[:len(rows)]
                    and len(rows) == sample["retained"], "prefix mismatch")
        samples.append(sample)
        print({k: v for k, v in sample.items() if k != "checkpoint_ms"}, flush=True)
    permission = "not tested"
    if os.name == "posix" and os.geteuid() != 0:
        locked = out / "restricted"
        locked.mkdir(mode=0o500)
        if not os.access(locked, os.W_OK):
            result = subprocess.run(cmd + ["ingest", str(locked / "log"), "--receipts"],
                                    input=b"".join(v for _, v in wire[:3]), capture_output=True, timeout=30)
            require(result.returncode != 0 and not result.stdout and not (locked / "log").exists(),
                    "write denial returned success or data")
            permission = "denied without receipt"
            locked.chmod(0o700)
    summary = dict(schema="kinet.receipt-trial/1", system=platform.system(), arch=platform.machine(),
                   python=platform.python_version(), events=count, write_permission=permission,
                   app_sha256=store.checksum(app.read_bytes()),
                   source_id=store.checksum(core.dumps(data).encode()), samples=samples)
    (out / "result.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print("Permission trial:", permission)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    require(args.out.resolve().parent == ROOT / ".work" and not (ROOT / ".work").is_symlink(),
            "use a fresh direct child of .work")
    trial(args.app.resolve(strict=True), args.out)
