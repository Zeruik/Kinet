"""Offline synthetic pairing walkthrough and archive CLI."""
import argparse
import json
from pathlib import Path
import sys

from tools.pair_policy import run
from tools.policy_trial import POLICIES, make, summary, digest


def demo():
    parser = argparse.ArgumentParser(description="Generate 24 synthetic windows and save policy-bound results")
    parser.add_argument("operation", choices=["demo"])
    parser.add_argument("policy", choices=POLICIES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rules = POLICIES[args.policy]
    args.output.mkdir()
    records, receipts = [], []
    unknown = late = missing = 0
    for i in range(24):
        root = args.output / str(i)
        root.mkdir()
        now, cut = make(root, i)
        catalog = (root/"catalog0").read_bytes()
        seal = digest(catalog)
        proof = json.loads((root/"proof-0000.json").read_bytes())["receipts"]
        missing += 33 - len(proof)
        unknown += sum(r["known_ns"] is None for r in proof)
        late += sum(r["known_ns"] is not None and r["known_ns"] > now for r in proof)
        path = root/"pair.json"
        ack = run(root, catalog, seal, now, rules, path)
        if ack["checkpoint_sha256"] != cut or ack["status"] != "saved":
            raise ValueError("unexpected receipt")
        records.append(json.loads(path.read_bytes()))
        receipts.append(dict(index=i, decision_ns=now, catalog_sha256=seal, **ack))
    result = dict(schema="kinet.synthetic-pair-trial/1", policy=rules, summary=summary(records),
                  proof_rows=dict(missing=missing, unknown=unknown, late=late), receipts=receipts)
    data = json.dumps(result, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    with (args.output/"report.json").open("xb") as f:
        f.write(data)
    # Separate from the original report so the legacy report digest is unchanged.
    windows = [dict(subject="Demo", session="Visit", experiment="Bench", run_id="bench",
                    seq="first", predictor="pose", reference="trial-host", epoch=0,
                    **{k: receipt[k] for k in ("decision_ns", "catalog_sha256",
                                               "checkpoint_sha256", "record_sha256")}) for receipt in receipts]
    plan = json.dumps(dict(schema="kinet.research-plan/1", policy=rules, windows=windows),
                      sort_keys=True, separators=(",", ":")).encode("ascii")
    with (args.output/"plan.json").open("xb") as f:
        f.write(plan)
    print(json.dumps(dict(policy=rules, summary=result["summary"], plan_sha256=digest(plan), proof_rows=result["proof_rows"],
                          report_sha256=digest(data))))


if __name__ == "__main__":
    if sys.argv[1:2] == ["demo"]:
        try:
            demo()
        except (ValueError, OSError):
            sys.exit("Incomplete demo. Preserve existing files and choose a new writable directory.")
    else:
        from tools.pair_policy import main
        main()
