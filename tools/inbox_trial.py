"""Synthetic process exits at both sides of a local SQLite commit."""
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(condition, error="inbox trial mismatch"):
    if not condition:
        raise RuntimeError(error)


def run(app):
    from kinet import archive, core, inbox, synthetic

    def call(*args, failure=False):
        child = subprocess.run([*python, app, "inbox", *args], capture_output=True, timeout=30)
        if failure:
            check(child.returncode == 2 and not child.stdout, "expected a clean CLI rejection")
        else:
            check(child.returncode == 0, child.stderr.decode(errors="replace"))
            return json.loads(child.stdout)

    def crash(mode, batch):
        proc = subprocess.run([*python, __file__, app, mode, folder, batch],
                              capture_output=True, timeout=30)
        check(proc.returncode == (81 if mode == "before" else 82) and not proc.stdout,
              "commit interruption did not run")

    def batch(name, cut, prev, pairs):
        request = dict(schema=inbox.SCHEMA, previous=prev, as_of_ns=cut, run_id="trial",
                       seq="S001", predictor="m", streams=r["streams"], deliveries=pairs)
        file = tmp / name
        file.write_text(json.dumps(request), encoding="utf8")
        return file

    python = [sys.executable, "-I", "-S", "-B", "-X", "utf8"]
    r = synthetic.generate(seed=3, seconds=.5, sequences=1)
    events = sorted(r["events"], key=lambda p: (p["received_ns"], p["stream"], p["n"]))
    # Producer knows delivery only for some arrivals. Do not send unconfirmed payloads.
    known = [(p["received_ns"] + (110_000_000 if p["n"] % 4 == 2 else 0), p)
             for p in events if p["stream"] != "telemetry" and
             not (p["stream"] == "vision" and p["received_ns"] > 200_000_000)]
    gate = archive.DeliveryGate("trial", "S001", "m", r["streams"])
    with tempfile.TemporaryDirectory(dir=ROOT/".work", prefix="inbox ") as scratch:
        tmp = Path(scratch)
        folder = tmp / "新 收件箱"
        head = call("init", folder)["head"]
        counts = []
        prior = -1
        for i, cut in enumerate((100_000_000, 300_000_000, core.NS)):
            deliveries = [[t, p] for t, p in known if t <= cut]
            deliveries += [[None, None], deliveries[0]]
            expected = gate.advance(cut, deliveries)
            file = batch(str(i), cut, head, deliveries)
            if i == 0:
                crash("before", file)
                check(call("status", folder)["head"] == head)
            elif i == 1:
                crash("after", file)
                check(call("status", folder)["batches"] == 2)
            else:
                commands = [subprocess.Popen([*python, app, "inbox", "commit", folder, file],
                                             stdout=subprocess.PIPE) for _ in range(2)]
                try:
                    replies = [json.loads(c.communicate(timeout=30)[0]) for c in commands]
                    check(all(c.returncode == 0 for c in commands) and replies[0] == replies[1])
                finally:
                    for c in commands:
                        if c.poll() is None:
                            c.kill()
                            c.wait()
            receipt = call("commit", folder, file)
            check(receipt["index"] == i+1 and receipt["previous"] == head)
            check(receipt == inbox.commit(folder, json.loads(file.read_text("utf8"))))
            head = receipt["receipt"]
            rows = call("read", folder, head)["rows"]
            check(rows == expected)
            independent = sorted([(t, p["received_ns"], p["stream"], p["n"])
                                  for t, p in known if prior < t <= cut])
            check(independent == [(p["predictor_visible_ns"], p["received_ns"], p["stream"], p["n"])
                                  for p in rows])
            prior = cut
            check(all(row["predictor_visible_ns"] <= cut for row in rows))
            counts.append(len(rows))
        call("commit", folder, batch("stale", 2*core.NS, inbox.START, []), failure=True)
        call("status", folder, "--expected-head", inbox.START, failure=True)
        state = call("status", folder, "--expected-head", head)
        check(state["events"] == len(known) == sum(counts) and state["batches"] == 3)
        print(json.dumps(dict(host=sys.platform, counts=counts, excluded=len(events)-len(known), head=head,
                              pyz=hashlib.sha256(app.read_bytes()).hexdigest(),
                              before_commit="absent", after_commit="recovered", concurrent="same receipt")))


if __name__ == "__main__":
    app = Path(sys.argv[1]).resolve(strict=True)
    check(app.suffix == ".pyz" and app.is_relative_to(ROOT), "use a trusted local development zipapp")
    sys.path.insert(0, str(app))
    if len(sys.argv) == 2:
        run(app)
    else:
        # No application fault switches. Terminate only this disposable writer.
        from kinet import inbox
        mode, folder, file = sys.argv[2:]
        check(Path(folder).resolve().is_relative_to(ROOT/".work") and mode in ("before", "after"))
        connect = sqlite3.connect

        class Interrupted(sqlite3.Connection):
            def commit(self):
                check(self.in_transaction and self.total_changes == 1)
                if mode == "before":
                    os._exit(81)
                super().commit()
                os._exit(82)

        sqlite3.connect = lambda *a, **kw: connect(*a, factory=Interrupted, **kw)
        inbox.commit(Path(folder), json.loads(Path(file).read_text("utf8")))
