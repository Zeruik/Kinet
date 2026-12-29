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
    # Only the two transferred files and separately pinned digest reach the readers.
    def receive(folder, pin, total, matched):
        result = call("exchange.pyz", "verify", folder, pin, missing=True)[0]
        js = subprocess.check_output(["node", kit/"exchange.mjs", folder, pin], cwd=dest, timeout=30)
        assert json.loads(js) == result and len(result["features"]) == matched and result["windows"] == total
        print("Detached SDK", total, matched, pin, flush=True)

    for name, pin, total, matched in [
        ("walk", "eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d",12,9),
        ("cart", "926bcade295760a824d544e4678322d1f80c662caa8ed3bbebcb8e78d7553884",6,2),
        ("expired", "28ffbc39a5e09635431b78f217c83730f44839f05e0b7d945875bdc8326508e0",6,0),
    ]:
        example = call("exchange.pyz", "sample", name, name)[0]
        assert example["manifest_sha256"] == pin
        call("exchange.pyz", "sample", name, name, code=1)
        assert {p.name for p in (dest/name).iterdir()} == {"decisions.csv", "manifest.json"}
        receive(name, pin, total, matched)
        wrong = "0"*64
        call("exchange.pyz", "verify", name, wrong, code=2)
        bad = subprocess.run(["node", kit/"exchange.mjs", name, wrong], cwd=dest,
                             capture_output=True, timeout=30)
        assert bad.returncode and not bad.stdout
    expected = shown["plan_sha256"]
    packed = call("exchange.pyz", "pack", "tight-results", expected, "transfer")[0]
    call("exchange.pyz", "pack", "tight-results", "0"*64, "wrong", code=2)
    assert not (dest/"wrong").exists()
    receive("transfer", packed["manifest_sha256"], 24, 5)
    assert expected == "07fa5a0b6e09523598fbbaf5a99b9bd2f882e9eeffe43f28ac13026d456ec38e" and packed["manifest_sha256"] == "1f3c4500a6f887a5d031cb95d7edd91bcdfe7c66b76880c6af0428b61d0613b8"
    for runtime, files in (("python", ["exchange.pyz"]), ("node", ["exchange.mjs", "replay.mjs"])):
        clean = dest/("接收 "+runtime)
        clean.mkdir()
        for file in files:
            (clean/file).write_bytes((kit/file).read_bytes())
        for file in ("manifest.json","decisions.csv"):
            (clean/file).write_bytes((dest/"transfer"/file).read_bytes())
        if runtime == "python":
            args = [sys.executable, "-I", "-S", "-B", "-c",
                    "import sys,json,pathlib;sys.path.insert(0,'exchange.pyz');from tools.exchange import verify;"
                    "print(json.dumps(verify(pathlib.Path('.'),sys.argv[1])))"]
        else:
            args = ["node","--input-type=module","-e",
                    "import {verify} from './exchange.mjs'; console.log(JSON.stringify(verify('.',process.argv[1])))"]
        result = json.loads(subprocess.check_output([*args,packed["manifest_sha256"]], cwd=clean, timeout=30))
        assert result["windows"] == 24 and len(result["features"]) == 5
        if runtime == "python":
            reference = result
        else:
            assert reference == result
    print("Standalone Python and Node transfer verified", flush=True)
    assert before == snapshot()
    print("SDK accepted", len(before), "files unchanged, database bytes", (store/"results.db").stat().st_size)
    if sys.platform.startswith("linux"):
        import resource
        print("SDK maximum child RSS KiB", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
