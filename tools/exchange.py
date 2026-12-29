"""Create or independently read a detached, pinned research exchange."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.research import (HEADER, IDS, KEYS, PINS, LIMIT, check, digest, encode, persist,
                            read, render, token, validate_plan)

VERSION = "kinet.research-exchange/1"
STREAMS = ("imu", "vision")
REASONS = ("no_receipts", "unknown", "late", "unqualified")
STATUSES = ("matched", "missing_confirmed", "filtered", "uncertain", "outside")
SPEC = dict(table="kinet.research-table/1", parser="ascii-comma-lf/1", fields=HEADER,
            frame="world_xy", split_by="subject", group_by=IDS[:3], time_unit="ns",
            reference_scope=["run_id", "reference", "epoch"], source_scope=["device", "clock", "epoch"],
            capture="closed reference interval", decision="reference cutoff",
            received="reference arrival only", source="device local tick",
            predictor_visible="reference delivery", evidence_known="reference proof confirmation",
            visible="max of both deliveries and both confirmations",
            skew="closed absolute capture difference interval",
            null="all columns after record_sha256 empty unless matched",
            features=dict(zip(HEADER[-4:], ["m/s^2", "m/s^2", "m", "m"])),
            digests="SHA-256, integrity only", policy="kinet.pair-policy/1",
            outcomes=list(STATUSES), missing_stream_reasons=list(REASONS))


def reasons(folder, w):
    report = json.loads(read(folder/"pair.json"))
    missing = [s for s in STREAMS if not report["confirmed"][s]]
    stamps = {s: [] for s in missing}
    catalog = read(folder/"catalog0", LIMIT)
    check(digest(catalog) == w["catalog_sha256"])
    for n, segment in enumerate(json.loads(catalog)["segments"]):
        data = read(folder/f"proof-{n:04d}.json", LIMIT)
        check(digest(data) == segment["proof_sha256"])
        for r in json.loads(data)["receipts"]:
            if r["stream"] in stamps:
                stamps[r["stream"]].append(r["known_ns"])
    result = {}
    for s, times in stamps.items():
        result[s] = ("no_receipts" if not times else "unknown" if all(t is None for t in times)
                     else "late" if all(t is not None and t > w["decision_ns"] for t in times)
                     else "unqualified")
    return result


def tick(cell):
    check(re.fullmatch(r"0|[1-9][0-9]{0,15}", cell) and int(cell) < 2**53)
    return int(cell)


def matched(row, p, now):
    check(row["frame"] == "world_xy")
    bounds, times = [], []
    for s in STREAMS:
        cells = [row[f"{s}_{k}"] for k in KEYS]
        token(cells[0])
        token(cells[1])
        seq, _, lo, hi, rx, visible, known = map(tick, cells[2:])
        check(seq < 2**32 and now-p["max_age_ns"] <= lo <= hi <= rx <= min(visible, known))
        bounds.append((lo, hi))
        times.extend([visible, known])
    check(max(times) == tick(row["visible_ns"]) <= now-p["min_lead_ns"])
    (a,b), (c,d) = bounds
    check(tick(row["skew_lo_ns"]) == max(0, a-d, c-b))
    check(tick(row["skew_hi_ns"]) == max(b-c, d-a) <= p["max_skew_ns"])
    values = [row[k] for k in HEADER[-4:]]
    check(all(re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?(e[+-]?\d+)?", v) and math.isfinite(float(v))
              for v in values))
    return list(map(float, values))


def inspect(data, pin, csv):
    check(len(data) <= 1048576 and len(csv) <= 1048576 and digest(data) == pin)
    m = json.loads(data)
    check(data == encode(m) and set(m) == {"schema", "contract", "plan", "plan_sha256", "policy_sha256",
                                          "table_sha256", "diagnostics"})
    check(m["schema"] == VERSION and m["contract"] == SPEC and m["table_sha256"] == digest(csv))
    plan = m["plan"]
    check(digest(encode(plan)) == m["plan_sha256"])
    validate_plan(plan)
    check(digest(encode(plan["policy"])) == m["policy_sha256"])
    lines = csv.decode("ascii").split("\n")
    check(lines.pop() == "" and lines.pop(0) == ",".join(HEADER))
    check(type(m["diagnostics"]) is list and len(lines) == len(plan["windows"]) == len(m["diagnostics"]))
    features = []
    for i, (line, w, diag) in enumerate(zip(lines, plan["windows"], m["diagnostics"])):
        cells = line.split(",")
        check(len(cells) == len(HEADER))
        row = dict(zip(HEADER, cells))
        check(all(row[k] == str(v) for k, v in w.items()) and row["policy_sha256"] == m["policy_sha256"])
        status = row["outcome"]
        check(status in STATUSES and type(diag) is dict and set(diag) == {"outcome", "missing"})
        check(diag["outcome"] == status and type(diag["missing"]) is dict)
        check(bool(diag["missing"]) == (status == "missing_confirmed"))
        check(all(s in STREAMS and r in REASONS for s, r in diag["missing"].items()))
        if status == "matched":
            features.append([i, matched(row, plan["policy"], w["decision_ns"])])
        else:
            check(not any(cells[HEADER.index("record_sha256")+1:]))
    return dict(windows=len(lines), features=features,
                outcomes=dict(Counter(d["outcome"] for d in m["diagnostics"])))


def pack(root, pin, dest):
    csv, plan, policy_pin, _ = render(root, pin)
    diagnostics = []
    for i, line in enumerate(csv.decode("ascii").splitlines()[1:]):
        status = line.split(",")[HEADER.index("outcome")]
        detail = reasons(root/str(i), plan["windows"][i]) if status == "missing_confirmed" else {}
        diagnostics.append(dict(outcome=status, missing=detail))
    data = encode(dict(schema=VERSION, contract=SPEC, plan=plan, plan_sha256=pin,
                       policy_sha256=policy_pin, table_sha256=digest(csv), diagnostics=diagnostics))
    seal = digest(data)
    result = inspect(data, seal, csv)
    dest.mkdir()
    persist(dest/"decisions.csv", csv)
    persist(dest/"manifest.json", data)
    return dict(manifest_sha256=seal, windows=result["windows"], outcomes=result["outcomes"])


def verify(folder, pin):
    return inspect(read(folder/"manifest.json"), pin, read(folder/"decisions.csv"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest="cmd", required=True)
    for op in ("pack", "verify"):
        parser = commands.add_parser(op)
        parser.add_argument("folder", type=Path)
        parser.add_argument("pin")
        if op == "pack":
            parser.add_argument("out", type=Path)
    args = ap.parse_args()
    try:
        result = pack(args.folder, args.pin, args.out) if args.cmd == "pack" else verify(args.folder, args.pin)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, OverflowError):
        ap.error("invalid exchange, unsupported version, failed audit or occupied destination")
