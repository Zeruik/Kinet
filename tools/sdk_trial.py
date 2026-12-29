"""Exercise the actual extracted SDK, including an offline gap and a fresh process."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.sdk import archive, NAME, PINS

EXPECTED = [
    "c768244b6457398784ab233a44f976f9db436ea88b55a7eb9551195b9f4816a3",
    "e1aae1c3202044c534b299604a03ba8535d7a2a32e36a0677f70ccd64cc9ff01",
    "02bf97e4fb3ba871b014b0e84bbb8dc73cac0492f99b164e7e2876f1a28c1385",
    "068ec99971f072439c38e6b2560ac57f9214dd5f4a9ddf20e748a43b48eaf483",
]


def run(dest, fixture, package=None):
    dest.mkdir()
    data = archive(fixture)
    if package:
        if data != package.read_bytes():
            raise ValueError("SDK release bytes differ from rebuild")
    else:
        package = dest / NAME
        package.write_bytes(data)
    print(sha256(data).hexdigest(), NAME, flush=True)
    kit = dest / "离线 SDK"
    kit.mkdir()
    with ZipFile(io.BytesIO(package.read_bytes())) as z:
        for name in z.namelist():
            assert Path(name).name == name and ":" not in name and "\\" not in name
            with (kit / name).open("xb") as out:
                out.write(z.read(name))

    def snapshot():
        return {f.name: sha256(f.read_bytes()).hexdigest() for f in kit.iterdir()}
    before = snapshot()
    for line in (kit / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ")
        assert before[name] == h

    def call(tool, *args, missing=False, code=0):
        env = dict(os.environ)
        if missing:
            env["PATH"] = ""
        t = perf_counter()
        p = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", kit / tool, *args],
                           env=env, cwd=dest, capture_output=True, timeout=60)
        ms = round((perf_counter()-t)*1000, 2)
        assert p.returncode == code, p.stderr[:200]
        print(tool, args[0] if tool == "consumer.py" else "walkthrough", ms, "ms", flush=True)
        return [json.loads(line) for line in p.stdout.splitlines()]

    store = dest / "saved"
    call("sdk_demo.py", store, missing=True, code=2)
    assert not store.exists()
    first = call("sdk_demo.py", store, "--through", "3")
    assert [r["sha256"] for r in first] == EXPECTED[:3]
    assert all(r["status"] == "saved" for r in first)
    assert first[2]["counters"] == {"imu": None, "vision": None}
    assert call("consumer.py", "lookup", store, "4", PINS[3])[0]["status"] == "unknown"
    cut = kit / "cut-4.json"
    assert call("consumer.py", "verify", store, cut, PINS[3])[0]["status"] == "verified"
    assert call("consumer.py", "lookup", store, "4", PINS[3])[0]["status"] == "unknown"
    partial = dest / "partial"
    partial.write_bytes(cut.read_bytes()[:-1])
    assert call("consumer.py", "apply", store, partial, PINS[3], code=2)[0]["status"] == "unknown"
    resumed = call("sdk_demo.py", store, "--resume")
    assert [r["status"] for r in resumed] == ["duplicate"]*3 + ["saved"]
    assert [r["sha256"] for r in resumed] == EXPECTED
    assert resumed[-1]["counters"] == {"imu": 103, "vision": 12}
    assert call("consumer.py", "lookup", store, "4", PINS[3])[0]["output_sha256"] == EXPECTED[-1]
    assert call("consumer.py", "apply", store, cut, PINS[3])[0]["status"] == "duplicate"
    assert call("consumer.py", "audit", store, cut, PINS[3])[0]["output_sha256"] == EXPECTED[-1]
    output = Path("tight-results")
    call("pair.pyz", "demo", "automatic", output, code=2)
    assert not (dest/output).exists()
    shown = call("pair.pyz", "demo", "tight", output)[0]
    output = dest/output
    report = (output/"report.json").read_bytes()
    assert sha256(report).hexdigest() == shown["report_sha256"]
    assert shown["report_sha256"] == "d5917959b87bfd5ff76ebb2fad0989017d6e7c515b2a3392fc6a6359d298a25b"
    assert shown["summary"]["usable"] == 5 and shown["summary"]["total"] == 24
    assert shown["proof_rows"] == {"unknown": 7, "missing": 24, "late": 8}
    call("pair.pyz", "demo", "wide", output, code=1)
    assert report == (output/"report.json").read_bytes()
    for r in json.loads(report)["receipts"]:
        folder = output.relative_to(dest)/str(r["index"])
        params = [str(r["decision_ns"]), "kinet.pair-policy/1", "2000000", "35000000", "0"]
        seal = r["catalog_sha256"]
        record = folder/"pair.json"
        if not r["index"]:
            audit = call("pair.pyz", "audit", folder, folder/"catalog0", seal, *params, record)[0]
            assert audit["status"] == "verified" and audit["record_sha256"] == r["record_sha256"]
        js = subprocess.check_output(["node", kit/"pair_policy.mjs", folder/"cut0",
            r["checkpoint_sha256"], "bench", "first", "pose", "trial-host", "0", *params,
            seal, record, r["record_sha256"]], cwd=dest, timeout=30)
        assert json.loads(js) == json.loads((dest/record).read_bytes())
    print("Packaged pairs verified", shown, flush=True)
    assert before == snapshot()
    print("SDK accepted", len(before), "files unchanged, database bytes", (store/"results.db").stat().st_size)
    if sys.platform.startswith("linux"):
        import resource
        print("SDK maximum child RSS KiB", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
