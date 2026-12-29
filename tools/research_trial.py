"""Generate synthetic sessions with the released 0.9.0 policy CLI and verify their transfer."""
import csv
from pathlib import Path
import json
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kinet import clock_window, inbox
from tools.interval_trial import signals, MS, raw, PY
from tools.research import SCHEMA, digest, encode, export, policy

KIT = "ebd4db506e0c7ac12a45ecda09d57b7d6f83f65c1df095108011206973fc6f9e"
RULES = policy("kinet.pair-policy/1", 6*MS, 40*MS, 0)


def execute(cmd, fail=False):
    p = subprocess.run(cmd, capture_output=True, timeout=45)
    if fail:
        assert p.returncode and not p.stdout
        return
    assert not p.returncode, p.stderr[:300]
    return json.loads(p.stdout)


def sample(folder, index, app, shift=0):
    folder.mkdir()
    session, slot = divmod(index, 3)
    start = 9000 + slot*200
    batch, proof = signals(start, None, "clean")
    batch["run_id"] = proof["run_id"] = f"route{session}"
    for _, r in batch["deliveries"]:
        n = r["n"]
        if r["stream"] == "vision":
            r["values"] = dict(cx=(n+session)/200 + shift, cy=session/16)
        else:
            r["values"] = dict(ax=(n%11-5)/8, ay=-session/4)
    now = batch["as_of_ns"]
    for r in proof["receipts"]:
        if r["stream"] == "vision":
            if index == 4:
                r["known_ns"] = None
            elif index == 9:
                r["known_ns"] = now+1
            else:
                r["known_ns"] += MS
    if index == 7:
        proof["receipts"] = [r for r in proof["receipts"] if r["stream"] == "imu"]
    return seal_sample(folder, app, batch, proof, RULES, ("Fern","Fern","Oak","Pine")[session],
                       f"visit{session}", "Walk")


def seal_sample(folder, app, batch, proof, rules, subject, session, experiment):
    now = batch["as_of_ns"]
    box = folder/"box-0000"
    inbox.create(box)
    receipt = proof["receipt"] = inbox.commit(box, batch)["receipt"]
    evidence = raw(proof)
    (folder/"proof-0000.json").write_bytes(evidence)
    _, state = clock_window.roll(box, receipt, evidence, evidence_sha256=digest(evidence),
        seq="first", predictor="pose", epoch=0, as_of_ns=now)
    (folder/"cut0").write_bytes(state)
    catalog = raw(dict(schema="kinet.clock-catalog/1", seq="first", predictor="pose", epoch=0,
        segments=[dict(receipt=receipt, as_of_ns=now, proof_sha256=digest(evidence), checkpoint_sha256=digest(state))]))
    (folder/"catalog0").write_bytes(catalog)
    ack = execute([*PY, app, "save", folder, folder/"catalog0", digest(catalog), str(now),
                   rules["schema"], str(rules["max_skew_ns"]), str(rules["max_age_ns"]),
                   str(rules["min_lead_ns"]), folder/"pair.json"])
    return dict(subject=subject, session=session,
                experiment=experiment, run_id=batch["run_id"], seq="first", reference="trial-host",
                predictor="pose", epoch=0, decision_ns=now, catalog_sha256=digest(catalog),
                checkpoint_sha256=digest(state), record_sha256=ack["record_sha256"])


def trial(root, app):
    if digest(app.read_bytes()) != "6d4e7ac7a3819cfb452eba2b1e3f5516224219c8eba9eb798fb510fda4e2dfe0":
        raise ValueError("expected the public 0.9.0 SDK ZIP")
    root.mkdir()
    with ZipFile(app) as z:
        payload = z.read("pair.pyz")
    if digest(payload) != KIT:
        raise ValueError("unexpected CLI")
    app = root/"pair.pyz"
    app.write_bytes(payload)
    def generate(base, changed):
        base.mkdir()
        windows = [sample(base/str(i), i, app, int(changed and i == 11)) for i in range(12)]
        data = encode(dict(schema=SCHEMA, policy=RULES, windows=windows))
        (base/"plan.json").write_bytes(data)
        return digest(data)

    source = root/"source"
    pin = generate(source, False)
    out = root/"decisions.csv"
    def snapshot():
        return {p:digest(p.read_bytes()) for p in source.rglob("*") if p.is_file()}
    before = snapshot()
    cmd = [*PY, ROOT/"tools/research.py", source, pin, out]
    result = execute(cmd)
    print(result, flush=True)
    assert result["table_sha256"] == "acf1c9fb020d785cbcb458ddbd82406e599f91c0a7b625d5efcac384ea0aee8f"
    assert result["outcomes"] == {"matched":9, "missing_confirmed":3}
    assert export(source, pin, out)["status"] == "duplicate"
    def peer(base, seal, file):
        return ["node", ROOT/"tools/research.mjs", base, seal, file, digest(file.read_bytes())]
    assert execute(peer(source,pin,out))["outcomes"] == result["outcomes"]
    with out.open(encoding="ascii") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 12 and len({r["subject"] for r in rows}) == 3
    for i, row in enumerate(rows):
        if i in (4,7,9):
            assert not any(row[k] for k in ("visible_ns","ax[m/s^2]","cx[m]"))
        else:
            assert int(row["visible_ns"]) == int(row["decision_ns"])-9*MS
    fork = root/"later"
    later = generate(fork, True)
    other = root/"later.csv"
    export(fork,later,other)
    assert execute(peer(fork,later,other))["windows"] == 12
    lines, changed = out.read_bytes().splitlines(True), other.read_bytes().splitlines(True)
    assert lines[:-1] == changed[:-1] and lines[-1] != changed[-1]
    execute(cmd[:-3]+[source, "0"*64, root/"invalid.csv"], True)
    assert not (root/"invalid.csv").exists()
    execute(cmd[:-3]+[fork,later,out], True)
    assert out.read_bytes() == b"".join(lines)
    for i, data in enumerate((out.read_bytes().replace(b"ax[m/s^2]",b"ax[g]"),
                              b"".join(lines[:5]+lines[6:]), b"".join(lines[:-1]+lines[1:2]),
                              out.read_bytes().replace(b"Fern",b"Oak",1), other.read_bytes())):
        bad = root/f"bad{i}.csv"
        bad.write_bytes(data)
        execute(peer(source,pin,bad), True)
    for field, value in (("subject","Other"), ("decision_ns",9200*MS), ("record_sha256","0"*64),
                         ("policy",1)):
        plan = json.loads((fork/"plan.json").read_bytes())
        if field == "policy":
            plan["policy"]["min_lead_ns"] = value
        else:
            plan["windows"][1][field] = value
        data = encode(plan)
        original = (fork/"plan.json").read_bytes()
        try:
            (fork/"plan.json").write_bytes(data)
            execute(cmd[:-3]+[fork,digest(data),root/"invalid.csv"], True)
            execute(peer(fork,digest(data),other), True)
            assert not (root/"invalid.csv").exists()
        finally:
            (fork/"plan.json").write_bytes(original)
    assert snapshot() == before
    print("Research verified 12 decisions, 11 early rows unchanged, 15 refusals, originals",len(before))


if __name__ == "__main__":
    trial(*(Path(p).resolve() for p in sys.argv[1:]))
