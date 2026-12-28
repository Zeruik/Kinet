"""Exercise the packaged recorder with paced synthetic arrivals and a forced stop."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kinet import archive, archive_store as store, core, synthetic


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def peak(pid):
    """Peak resident bytes before termination, scoped to our child only."""
    if sys.platform == "linux":
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
    if sys.platform == "win32":
        import ctypes as c
        kernel = c.WinDLL("kernel32")
        kernel.OpenProcess.restype = c.c_void_p
        handle = c.c_void_p(kernel.OpenProcess(0x0410, False, pid))
        if handle:
            try:
                # PROCESS_MEMORY_COUNTERS starts with two DWORDs, then PeakWorkingSetSize.
                buf = c.create_string_buffer(8 + 8 * c.sizeof(c.c_size_t))
                if c.WinDLL("psapi").GetProcessMemoryInfo(handle, buf, len(buf)):
                    return c.c_size_t.from_buffer(buf, 8).value
            finally:
                kernel.CloseHandle(handle)
    return None


def episode(seed):
    r = synthetic.generate(seed=seed, sequences=1, seconds=0.5)
    # A real counter hole and an out-of-order IMU event spanning several samples.
    r["events"] = [p for p in r["events"] if not (p["stream"] == "imu" and p["n"] == 25)]
    for p in r["events"]:
        if p["stream"] == "imu" and p["n"] == 9:
            p["received_ns"] += 75_000_000
    r["events"].sort(key=core._arrival)
    core.validate(r)
    return r


def trial(app, out, checkpoint_tail, segments):
    out.mkdir()
    src, dst = out / "interrupted", out / "prefix"
    cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(app)]
    first, second = episode(613), episode(612 + segments)
    names = ["before"] + [f"epoch{i}" for i in range(1, segments-1)] + ["reset"]
    hashes = []
    acks, latency = [], []
    sent = 0
    started = time.perf_counter()
    with subprocess.Popen(cmd + ["archive", "ingest", str(src), "--receipts"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        guard = threading.Timer(60, proc.kill)
        guard.start()
        try:
            for epoch, name in enumerate(names):
                recording = episode(613 + epoch)
                hashes.append(store.checksum(core.dumps(recording).encode()))
                lines = list(archive.ndjson(name, recording))
                proc.stdin.write(lines[0])
                origin = time.perf_counter()
                for i, p in enumerate(recording["events"], 1):
                    due = origin + p["received_ns"] / core.NS
                    if due > time.perf_counter():
                        time.sleep(max(0, due - time.perf_counter()))
                    proc.stdin.write(lines[i])
                    proc.stdin.flush()
                    sent += 1
                    if i % 8 == 0 or ((name != "reset" or checkpoint_tail) and i == len(lines) - 2):
                        ident = len(acks) + 1
                        msg = dict(kind="checkpoint", schema="kinet.checkpoint/1", id=ident)
                        t = time.perf_counter_ns()
                        proc.stdin.write(store.encode(msg) + b"\n")
                        proc.stdin.flush()
                        ack = json.loads(proc.stdout.readline())
                        latency.append((time.perf_counter_ns() - t) / 1e6)
                        check((ack["schema"], ack["id"], ack["run_id"], ack["events"], ack["run_events"])
                              == ("kinet.receipt/1", ident, name, sent, i), "bad acknowledgement")
                        acks.append(ack)
                if name != "reset":
                    proc.stdin.write(lines[-1])
            # Both arms omit the run end. Only one confirms the final six events.
            time.sleep(0.32)
            memory = peak(proc.pid)
            check(proc.poll() is None, "recorder exited early")
        finally:
            guard.cancel()
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
    check(proc.returncode != 0, "expected a forced stop")
    duration = time.perf_counter() - started
    original = {p.name: digest(p) for p in src.iterdir()}
    start = time.perf_counter_ns()
    info = archive.recover(src, dst)
    recovery_ms = (time.perf_counter_ns() - start) / 1e6
    check(original == {p.name: digest(p) for p in src.iterdir()}, "source changed")
    check(info["recovery"]["unknown_tail"] and info["sealed_runs"] == segments - 1, "lost partial status")
    check(acks[-1]["receipt"] in [json.loads(x)["digest"] for x in
                                 (dst / store.LOG).read_bytes().splitlines()], "missing receipt")
    index = dst / store.INDEX
    expected = digest(index)
    times = []
    for bad in (b"", b"bad index"):
        index.write_bytes(bad)
        t = time.perf_counter_ns()
        archive.reindex(dst)
        times.append((time.perf_counter_ns() - t) / 1e6)
        check(digest(index) == expected, "different rebuilt index")

    def cli(*args):
        return subprocess.check_output(cmd + list(map(str, args)), timeout=45)

    export = out / "sealed.json"
    cli("archive", "extract", dst, "before", "-o", export)
    check(core.loads(export.read_text("utf8"), "json") == first, "export changed")
    replay = cli("replay", export, "--speed", "0")
    check(list(map(json.loads, replay.splitlines())) == core.events(first), "replay mismatch")
    check([row["source_id"] for row in info["catalog"][:-1]] == hashes[:-1],
          "sealed segment digest changed")
    count = info["events"] - sum(row["events"] for row in info["catalog"][:-1])
    check(acks[-1]["run_events"] <= count <= len(second["events"]), "acknowledged loss")
    ref = core.events({**second, "events": second["events"][:count]})
    received = sorted(ref, key=core._arrival)
    for clock, rows in (("capture", ref), ("received", received)):
        q = cli("archive", "query", dst, "reset", "S001", "--limit", 500, "--clock", clock)
        check(list(map(json.loads, q.splitlines())) == rows, "partial replay mismatch")
        (out / (clock + ".jsonl")).write_bytes(q)
    check(any("late" in p["flags"] for p in ref) and any("gap" in p["flags"] for p in ref),
          "fixture failed to exercise disorder")
    errors = []
    for p in received:
        m = second["streams"][p["stream"]]
        errors.append(abs(p["t_ns"] - round((p["source_ns"] - m["origin_ns"]) * 1e6 /
                                           (1_000_000 + m["drift_ppm"]))))
    warm = sorted(latency[1:])
    check(count == len(second["events"]) or not checkpoint_tail, "lost final batch")
    result = dict(schema="kinet.stop-trial/1", os=platform.system(), arch=platform.machine(),
                  python=platform.python_version(), app=digest(app), peak_resident_bytes=memory,
                  input_sha256=hashes, segments=segments,
                  checkpoint_tail=checkpoint_tail, sent=sent, confirmed=acks[-1]["events"], recovered=info["events"],
                  confirmed_lost=0, sent_missing_fraction=(sent - info["events"]) / sent,
                  elapsed_s=duration, recovery_ms=recovery_ms, rebuild_ms=times,
                  checkpoint_ms=latency, warm_p50_ms=warm[math.ceil(len(warm)*.5)-1],
                  warm_p95_ms=warm[math.ceil(len(warm)*.95)-1], index_sha256=expected,
                  max_clock_rounding_error_ns=max(errors), receipts=acks)
    (out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("receipts", "checkpoint_ms", "input_sha256")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="your verified local Kinet zipapp")
    parser.add_argument("out", type=Path, help="new child directory of .work")
    parser.add_argument("--checkpoint-tail", action="store_true", help="also confirm the partial batch")
    parser.add_argument("--segments", type=int, choices=range(2, 25), default=2)
    args = parser.parse_args()
    check(args.out.resolve().parent == ROOT / ".work" and not (ROOT / ".work").is_symlink(),
          "use a fresh direct child of .work")
    trial(args.app.resolve(strict=True), args.out, args.checkpoint_tail, args.segments)
