"""Compare synthetic replay selections with the development CLI. MIT, see LICENSE.

从可信源码根目录执行 / Run from the trusted checkout with Python 3.11+
    python3 -ISB examples/history_selection.py
    python3 -ISB examples/history_selection.py A EXPECTED_SHA256

A 取闭区间内的两行。B 纳入第三行再截断。输出相同，查询不同。
A selects two rows by time. B includes a third before limiting to two.
Keep the expected selection digest separately. Without it the query remains
unverified. A generated digest alone proves neither authorship nor delivery.
独立保存预期查询摘要。缺少摘要时查询未核实。摘要不能证明来源身份或实际交付。
This example checks capture history only. No files are published or replaced.
仅复验采集历史，使用临时合成输入，不写入用户记录。
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sample():
    return encode({
        "schema": "kinet.recording/1", "source": "synthetic",
        "streams": {"telemetry": {
            "device": "sample", "clock": "local", "frame": "base_link",
            "origin_ns": 1000, "drift_ppm": 0, "units": {"battery": "%"}}},
        "events": [
            {"seq": "Tray", "stream": "telemetry", "n": n, "flags": [],
             "source_ns": 1000 + t, "received_ns": t + 7000,
             "values": {"battery": 90 - n}}
            for n, t in enumerate((10000, 20000, 30000))]})


def replay(path, source, end, limit):
    command = [sys.executable, "-EsSB", "-m", "kinet", "replay", str(path),
               "--speed", "0", "--history", "kinet.history/1", digest(source),
               "--seq", "Tray", "--stream", "telemetry", "--start-ns", "10000",
               "--end-ns", str(end), "--limit", str(limit)]
    result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, timeout=15)
    if result.returncode or result.stderr:
        raise ValueError("History replay failed. Check the development CLI version.")
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    if len(rows) != 2:
        raise ValueError("Expected two complete history rows.")
    for index, row in enumerate(rows):
        event = row["event"]
        if (row["schema"] != "kinet.history/1" or row["timeline"] != "capture"
                or row["file_sha256"] != digest(source) or row["source"] != "synthetic"
                or row["predictor_delivery_ns"] is not None
                or row["predictor_visible_ns"] is not None
                or event["seq"] != "Tray" or event["stream"] != "telemetry"
                or event["n"] != index or event["t_ns"] != (index + 1) * 10000):
            raise ValueError("Unexpected history row.")
    selection = {"schema": "kinet.history-query/1", "history_schema": "kinet.history/1",
                 "file_sha256": digest(source), "history_sha256": digest(result.stdout),
                 "timeline": "capture", "seq": "Tray", "streams": ["telemetry"],
                 "start_ns": 10000, "end_ns": end, "limit": limit, "rows": len(rows)}
    return result.stdout, selection


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("selection", nargs="?", choices=["A", "B"])
    parser.add_argument("expected_sha256", nargs="?")
    args = parser.parse_args()
    if args.selection and args.expected_sha256 is None:
        parser.error("Provide an independent digest for the requested selection.")
    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "tray.json"
            source = sample()
            path.write_bytes(source)
            first, a = replay(path, source, 20000, 3)
            second, b = replay(path, source, 30000, 2)
            if first != second or path.read_bytes() != source:
                raise ValueError("History differs or source changed.")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"Replay rejected: {exc}\n")
    queries = {key: digest(encode(value)) for key, value in (("A", a), ("B", b))}
    if args.selection and queries[args.selection] != args.expected_sha256:
        parser.exit(2, "Selection digest mismatch. No fallback.\n")
    print(json.dumps({"history_sha256": digest(first), "rows": 2,
                      "selection_sha256": queries, "verified_selection": args.selection,
                      "predictor_delivery_ns": None, "predictor_visible_ns": None},
                     sort_keys=True))


if __name__ == "__main__":
    main()
