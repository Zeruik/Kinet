"""Read-only, decision-indexed research table from a trusted prefix plan."""
import argparse
from pathlib import Path
import json
import re
import sys
from collections import Counter

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.pair_policy import digest, encode, run, persist, policy
from kinet.clock_window import LIMIT

SCHEMA = "kinet.research-plan/1"
IDS = "subject session experiment run_id seq predictor reference".split()
PINS = "catalog_sha256 checkpoint_sha256 record_sha256".split()
KEYS = "device clock n source_ns capture_lo_ns capture_hi_ns received_ns predictor_visible_ns evidence_known_ns".split()
HEADER = IDS + "epoch decision_ns outcome policy_sha256".split() + PINS + [
    f"{s}_{key}" for s in ("imu", "vision") for key in KEYS
] + ["frame", "visible_ns", "skew_lo_ns", "skew_hi_ns", "ax[m/s^2]", "ay[m/s^2]", "cx[m]", "cy[m]"]


def check(ok, message="invalid research contract"):
    if not ok:
        raise ValueError(message)


def read(file, size=1048576):
    check(file.is_file() and not file.is_symlink())
    with file.open("rb") as f:
        data = f.read(size+1)
    check(len(data) <= size)
    return data


def token(value):
    check(type(value) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", value))
    return value


def validate_plan(plan):
    check(set(plan) == {"schema", "policy", "windows"} and plan["schema"] == SCHEMA)
    rules = plan["policy"]
    check(policy(rules["schema"], rules["max_skew_ns"], rules["max_age_ns"], rules["min_lead_ns"]) == rules)
    windows = plan["windows"]
    check(type(windows) is list and 1 <= len(windows) <= 512)
    owners, groups, last = {}, {}, {}
    for w in windows:
        check(set(w) == set(IDS + PINS + ["epoch", "decision_ns"]))
        labels = tuple(token(w[k]) for k in IDS)
        check(all(re.fullmatch("[0-9a-f]{64}", w[k]) for k in PINS))
        now = w["decision_ns"]
        check(all(type(n) is int and 0 <= n <= 2**53-1 for n in (now, w["epoch"])))
        group = labels[:3]
        identity = labels[3:] + (w["epoch"],)
        check(owners.setdefault(w["run_id"], group) == group and groups.setdefault(group, identity) == identity,
              "group or clock reset requires a distinct run and experiment")
        check(now > last.get(group, -1), "duplicate or reordered decision")
        last[group] = now


def render(root, pin):
    data = read(root/"plan.json")
    check(digest(data) == pin, "wrong plan digest")
    plan = json.loads(data)
    check(data == encode(plan))
    validate_plan(plan)
    rules = plan["policy"]
    counts = Counter()
    lines = [",".join(HEADER)]
    for i, w in enumerate(plan["windows"]):
        labels = tuple(w[k] for k in IDS)
        now = w["decision_ns"]
        directory = root/str(i)
        check(not directory.is_symlink())
        file = directory/"pair.json"
        record = read(file)
        check(digest(record) == w["record_sha256"])
        ack = run(directory, read(directory/"catalog0", LIMIT), w["catalog_sha256"], now, rules, file, audit=True)
        check(all(ack[k] == w[k] for k in PINS[1:]))
        report = json.loads(record)
        result = report["result"]
        check(all(w[k] == result[k] for k in IDS[3:] + ["epoch"]))
        status = result["status"]
        if status == "missing_confirmed" and all(report["confirmed"].values()):
            status = "filtered"
        counts[status] += 1
        row = [*labels, w["epoch"], now, status, ack["policy_sha256"], *(w[k] for k in PINS)]
        if status == "matched":
            a, b = (result["pair"][s] for s in ("imu", "vision"))
            for r in (a, b):
                row.extend([token(r["device"]), token(r["clock"]), r["n"], r["source_ns"],
                            *r["capture_ns"], r["received_ns"], r["predictor_visible_ns"], r["evidence_known_ns"]])
            gate = max(max(r["predictor_visible_ns"], r["evidence_known_ns"]) for r in (a, b))
            check(gate <= now)
            row.extend(["world_xy", gate, *result["skew_ns"], a["values"]["ax"], a["values"]["ay"],
                        b["values"]["cx"], b["values"]["cy"]])
        else:
            row.extend([""] * (len(HEADER)-len(row)))
        check(len(row) == len(HEADER))
        lines.append(",".join(map(str, row)))
    csv = ("\n".join(lines)+"\n").encode("ascii")
    return csv, plan, ack["policy_sha256"], dict(counts)


def export(root, pin, out):
    csv, plan, policy_pin, counts = render(root, pin)
    return dict(schema="kinet.research-table/1", status=persist(out, csv), table_sha256=digest(csv),
                plan_sha256=pin, policy_sha256=policy_pin, windows=len(plan["windows"]), outcomes=dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan_sha256")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.root, args.plan_sha256, args.out)))
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        parser.error("check plan, group, policy, archive and output path")
