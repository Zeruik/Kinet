"""Immutable pairing decisions rebuilt from original evidence."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kinet import clock_window
from tools.interval_pair import _select

VERSION = "kinet.pair-policy/1"
LIMIT = 1024 * 1024


def digest(data):
    return sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def policy(version, skew, age, lead):
    if version != VERSION or any(type(x) is not int or not 0 <= x <= 2**53-1 for x in (skew, age, lead)):
        raise ValueError("unsupported policy")
    return dict(schema=version, max_skew_ns=skew, max_age_ns=age, min_lead_ns=lead)


def evaluate(root, catalog, catalog_sha256, decision, rules):
    if type(rules) is not dict:
        raise ValueError("expected policy")
    p = policy(rules["schema"], rules["max_skew_ns"], rules["max_age_ns"], rules["min_lead_ns"])
    if rules != p:
        raise ValueError("unexpected policy field")
    w, state = clock_window.recover(root, catalog, catalog_sha256=catalog_sha256, as_of_ns=decision)
    counts = {s: sum(r["stream"] == s for r in w["rows"]) for s in ("imu", "vision")}
    eligible = [r for r in w["rows"] if decision - r["capture_ns"][0] <= p["max_age_ns"] and
                decision - max(r["predictor_visible_ns"], r["evidence_known_ns"]) >= p["min_lead_ns"]]
    result = _select(dict(w, rows=eligible), state, p["max_skew_ns"])
    report = dict(schema="kinet.pair-record/1", policy=p, policy_sha256=digest(encode(p)),
                  catalog_sha256=catalog_sha256, confirmed=counts, result=result)
    return encode(report) + b"\n"


def persist(path, data):
    """Publish a complete result without replacing an existing file."""
    if len(data) > LIMIT:
        raise ValueError("record too large")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = tmp.name
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            os.unlink(name)
            raise
    try:
        try:
            os.link(name, path)
            return "saved"
        except FileExistsError:
            if path.is_symlink() or not path.is_file():
                raise ValueError("invalid destination")
            with path.open("rb") as f:
                if f.read(LIMIT+1) != data:
                    raise ValueError("conflicting record")
            return "duplicate"
    finally:
        os.unlink(name)


def run(root, catalog, seal, decision, rules, path, *, audit=False):
    data = evaluate(root, catalog, seal, decision, rules)
    if audit:
        with path.open("rb") as f:
            if f.read(LIMIT+1) != data:
                raise ValueError("record mismatch")
        status = "verified"
    else:
        status = persist(path, data)
    report = json.loads(data)
    return dict(status=status, record_sha256=digest(data), policy_sha256=report["policy_sha256"],
                checkpoint_sha256=report["result"]["checkpoint_sha256"], outcome=report["result"]["status"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("operation", choices=("save", "audit"))
    ap.add_argument("root", type=Path)
    ap.add_argument("catalog", type=Path)
    ap.add_argument("seal")
    ap.add_argument("decision", type=int)
    ap.add_argument("version")
    for field in ("skew", "age", "lead"):
        ap.add_argument(field, type=int)
    ap.add_argument("record", type=Path)
    a = ap.parse_args()
    try:
        with a.catalog.open("rb") as f:
            catalog = f.read(clock_window.LIMIT+1)
        print(json.dumps(run(a.root, catalog, a.seal, a.decision, policy(a.version, a.skew, a.age, a.lead),
                             a.record, audit=a.operation == "audit")))
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        ap.error("unsupported policy, invalid evidence or conflicting result")


if __name__ == "__main__":
    main()
