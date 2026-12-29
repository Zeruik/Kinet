"""Local latest-pair consumer for trusted Kinet v0.7.0 checkpoints."""
import argparse
import os
from base64 import b64encode
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

if __package__:
    from .replay_receipt import verify, bounded
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from replay_receipt import verify, bounded


def digest(data):
    return sha256(data).hexdigest()


def raw(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def b64(data):
    return b64encode(data).decode("ascii")


def init(root):
    root.mkdir()
    with closing(sqlite3.connect(root / "results.db")) as db:
        db.executescript("""
        BEGIN IMMEDIATE;
        PRAGMA user_version=1;
        PRAGMA application_id=1263423043;
        CREATE TABLE results (idx INTEGER PRIMARY KEY, pin TEXT UNIQUE NOT NULL,
          receipt BLOB NOT NULL, receipt_digest TEXT NOT NULL, output BLOB NOT NULL,
          output_digest TEXT NOT NULL);
        CREATE TABLE cursor (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
          idx INTEGER NOT NULL, pin TEXT);
        INSERT INTO cursor VALUES(1,0,NULL);
        COMMIT;
        """)


def connect(root):
    file = root / "results.db"
    if root.is_symlink() or file.is_symlink() or not file.is_file():
        raise ValueError("missing local database")
    db = sqlite3.connect(file.absolute().as_uri() + "?mode=rw", uri=True, isolation_level=None)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        if (db.execute("PRAGMA application_id").fetchone() != (1263423043,) or
                db.execute("PRAGMA user_version").fetchone() != (1,)):
            raise ValueError("unrecognized local database")
        return db
    except Exception:
        db.close()
        raise


def record(db, index):
    row = db.execute("SELECT * FROM results WHERE idx=?", (index,)).fetchone()
    if not row:
        return None
    i, pin, receipt, seal, data, checksum = row
    if digest(receipt) != seal or digest(data) != checksum:
        raise ValueError("damaged result")
    ack = json.loads(receipt)
    if ack["index"] != i or ack["checkpoint_sha256"] != pin:
        raise ValueError("damaged receipt")
    return dict(index=i, checkpoint_sha256=pin, receipt=b64(receipt), pin=seal,
                output=b64(data), output_sha256=checksum)


def head(db):
    i, pin = db.execute("SELECT idx,pin FROM cursor WHERE singleton=1").fetchone()
    if db.execute("SELECT coalesce(max(idx),0) FROM results").fetchone()[0] != i:
        raise ValueError("cursor mismatch")
    prior = record(db, i)
    if (i and (not prior or prior["checkpoint_sha256"] != pin)) or (not i and pin is not None):
        raise ValueError("cursor mismatch")
    return i, prior


def lookup(root, index, pin):
    if type(index) is not int or index < 1 or len(pin) != 64 or any(ch not in "0123456789abcdef" for ch in pin):
        raise ValueError("invalid lookup")
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        i, _ = head(db)
        old = record(db, index)
        if not old:
            if index <= i:
                raise ValueError("missing saved result")
            return dict(status="unknown")
        if old["checkpoint_sha256"] != pin:
            return dict(status="conflict")
        return dict(status="saved", **old)


def latest(window):
    streams = {}
    for name in ("imu", "vision"):
        rows = (r for r in window["rows"] if r["stream"] == name)
        last = max(rows, key=lambda r: r["n"], default=None)
        streams[name] = None if last is None else {k: last[k] for k in
            ("n", "capture_ns", "values", "units", "predictor_visible_ns", "evidence_known_ns")}
    return dict(schema="kinet.latest-pair/1", as_of_ns=window["as_of_ns"], streams=streams)


def node_path():
    """Find an explicitly installed runtime, never an implicit current-directory executable."""
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip('"'))
        if not folder.is_absolute() or folder.resolve() == Path.cwd().resolve():
            continue
        exe = folder / ("node.exe" if os.name == "nt" else "node")
        if exe.is_file() and os.access(exe, os.X_OK):
            return str(exe.resolve())
    raise FileNotFoundError("Node.js 22+ required on PATH")


def validate(data, pin, prior, saved=None):
    if len(data) > 16 * 1024**2 or digest(data) != pin:
        raise ValueError("wrong checkpoint")
    state = json.loads(data)
    window = state["window"]
    expected = {k: window[k] for k in ("run_id", "seq", "reference", "predictor", "epoch", "as_of_ns")}
    expected["sha256"] = pin
    request = raw(dict(checkpoint=b64(data), expected=expected, prior=prior, saved=saved))
    child = subprocess.run([node_path(), Path(__file__).with_name("consumer.mjs")],
                           input=request, capture_output=True, timeout=30)
    if child.returncode:
        raise ValueError("Node rejected checkpoint or saved result")
    answer = json.loads(child.stdout)
    receipt = raw(answer["receipt"])
    seal = verify(data, pin, receipt)
    output = latest(window)
    if answer["output"] != output:
        raise ValueError("application output mismatch")
    payload = raw(output)
    return (state["index"], pin, receipt, seal, payload, digest(payload))


def apply(root, data, pin, *, dry=False, _phase=lambda phase: None):
    if len(data) > 16 * 1024**2 or digest(data) != pin:
        raise ValueError("wrong checkpoint")
    state = json.loads(data)
    index = state["index"]
    if type(index) is not int or index < 1:
        raise ValueError("invalid index")
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        i, prior = head(db)
        old = record(db, index)
        db.rollback()
        if old:
            return dict(status="duplicate" if old["checkpoint_sha256"] == pin else "conflict")
        if index != i + 1 or state["previous"] != (prior and prior["checkpoint_sha256"]):
            return dict(status="conflict")
        row = validate(data, pin, prior)
        if dry:
            return dict(status="verified", output_sha256=row[-1])
        db.execute("BEGIN IMMEDIATE")
        if head(db) != (i, prior):
            found = record(db, index)
            return dict(status="duplicate" if found and found["checkpoint_sha256"] == pin else "conflict")
        db.execute("INSERT INTO results VALUES(?,?,?,?,?,?)", row)
        _phase("inserted")
        db.execute("UPDATE cursor SET idx=?,pin=? WHERE singleton=1", (index, pin))
        _phase("before_commit")
        db.commit()
        _phase("after_commit")
        return dict(status="saved", index=index, output_sha256=row[-1])


def audit(root, data, pin):
    if len(data) > 16 * 1024**2 or digest(data) != pin:
        raise ValueError("wrong checkpoint")
    index = json.loads(data)["index"]
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        head(db)
        saved, prior = record(db, index), record(db, index - 1)
    if not saved or saved["checkpoint_sha256"] != pin:
        raise ValueError("no matching output")
    row = validate(data, pin, prior, saved)
    if row[-1] != saved["output_sha256"] or row[3] != saved["pin"]:
        raise ValueError("saved bytes differ")
    return dict(status="saved", index=index, output=json.loads(row[4]), output_sha256=row[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="op", required=True)
    for op in ("init", "verify", "apply", "lookup", "audit"):
        cmd = cmds.add_parser(op)
        cmd.add_argument("root", type=Path)
        if op != "init":
            if op == "lookup":
                cmd.add_argument("index", type=int)
            else:
                cmd.add_argument("file", type=Path)
            cmd.add_argument("pin")
    a = parser.parse_args()
    try:
        if a.op == "init":
            init(a.root)
            result = dict(status="created")
        elif a.op == "lookup":
            result = lookup(a.root, a.index, a.pin)
        else:
            data = bounded(a.file, 16 * 1024**2)
            result = (audit(a.root, data, a.pin) if a.op == "audit"
                      else apply(a.root, data, a.pin, dry=a.op == "verify"))
        print(json.dumps(result, allow_nan=False))
        return int(result["status"] == "conflict")
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError,
            sqlite3.Error, subprocess.SubprocessError):
        print('{"status":"unknown","error":"check inputs and local store"}')
        return 2


if __name__ == "__main__":
    sys.exit(main())
