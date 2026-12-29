"""Read two detached synthetic exchanges without the original archives."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.exchange import digest, encode, verify
from tools.research_trial import KIT, PY, RULES, SCHEMA, execute, sample, policy, seal_sample
from tools.roll_trial import MS, segment, local

CART = policy("kinet.pair-policy/1", 3*MS, 55*MS, 4*MS)


def cart(folder, index, app, change, offset_set=(10,13,6,10,10,10)):
    folder.mkdir()
    start = 14000 + index*200
    batch, proof = segment(start, 200, None)
    batch.update(run_id="cart", deliveries=[])
    proof.update(run_id="cart", receipts=[])
    for stream, period, delay in (("imu", 10, 5), ("vision", 40, 22)):
        offset = offset_set[index] if stream == "vision" else 0
        for j in range(200//period):
            t = start + period*j + offset
            n = index*(200//period)+j
            values = (dict(ax=(n%9-4)/16, ay=0.25) if stream == "imu" else
                      dict(cx=n/16+change, cy=0.0625))
            packet = dict(stream=stream, n=n, seq="first", source_ns=local(stream,t),
                          received_ns=(t+1)*MS, flags=[], values=values)
            batch["deliveries"].append([(t+delay)*MS, packet])
            known = (t+delay)*MS
            if index == 3 and stream == "imu":
                known = None
            if index == 4 and stream == "vision":
                known = batch["as_of_ns"]-MS
            proof["receipts"].append(dict(stream=stream, n=n, epoch=0, known_ns=known,
                ready_ns=local("processor",t+2), visible_ns=local("processor",t+3)))
    batch["deliveries"].sort(key=lambda x: x[0])
    return seal_sample(folder, app, batch, proof, CART, "Cedar", "visitA", "Cart")


def read_both(folder, pin, fail=False):
    a = execute([*PY, ROOT/"tools/exchange.py", "verify", folder, pin], fail)
    b = execute(["node", ROOT/"tools/exchange.mjs", folder, pin], fail)
    if not fail:
        assert a == b == verify(folder, pin)
    return a


def pack(source, out):
    seal = digest((source/"plan.json").read_bytes())
    ack = execute([*PY, ROOT/"tools/exchange.py", "pack", source, seal, out])
    pin = ack["manifest_sha256"]
    assert sorted(p.name for p in out.iterdir()) == ["decisions.csv", "manifest.json"]
    result = read_both(out, pin)
    assert result["outcomes"] == ack["outcomes"]
    print(out.name, pin, result["outcomes"], flush=True)
    return result, pin


def negative(folder, dest, pin):
    dest.mkdir()
    original = (folder/"decisions.csv").read_bytes()
    manifest = (folder/"manifest.json").read_bytes()
    read_both(folder, "0"*64, True)
    for fault in ("version","units","policy","group","cause","blank","late","skew","missing","short"):
        doc = json.loads(manifest)
        rows = [line.split(",") for line in original.decode().splitlines()]
        fields = rows[0]
        if fault == "version":
            doc["schema"] = "kinet.research-exchange/2"
        elif fault == "units":
            doc["contract"]["features"]["cx[m]"] = "mm"
        elif fault == "policy":
            doc["plan"]["policy"]["schema"] = "kinet.pair-policy/2"
            doc["policy_sha256"] = digest(encode(doc["plan"]["policy"]))
            for r in rows[1:]:
                r[fields.index("policy_sha256")] = doc["policy_sha256"]
        elif fault == "group":
            doc["plan"]["windows"][1]["subject"] = rows[2][0] = "Other"
        elif fault == "cause":
            doc["diagnostics"][4]["missing"]["vision"] = "invented"
        elif fault == "blank":
            rows[5][-1] = "0"
        elif fault == "late":
            rows[1][fields.index("visible_ns")] = rows[1][fields.index("imu_evidence_known_ns")] = "9200000001"
        elif fault == "skew":
            rows[1][fields.index("skew_hi_ns")] = "0"
        elif fault == "missing":
            rows[1][fields.index("vision_predictor_visible_ns")] = ""
        else:
            rows.pop()
        doc["plan_sha256"] = digest(encode(doc["plan"]))
        data = "".join(",".join(r)+"\n" for r in rows).encode()
        doc["table_sha256"] = digest(data)
        (dest/"decisions.csv").write_bytes(data)
        (dest/"manifest.json").write_bytes(encode(doc))
        read_both(dest, digest(encode(doc)), True)
    assert (folder/"manifest.json").read_bytes() == manifest and (folder/"decisions.csv").read_bytes() == original


def trial(root, sdk, baseline=False):
    if digest(sdk.read_bytes()) != "6d4e7ac7a3819cfb452eba2b1e3f5516224219c8eba9eb798fb510fda4e2dfe0":
        raise ValueError("expected public 0.9.0 SDK ZIP")
    root.mkdir()
    app = root/"pair.pyz"
    with ZipFile(sdk) as z:
        payload = z.read("pair.pyz")
    if digest(payload) != KIT:
        raise ValueError("unexpected producer")
    app.write_bytes(payload)
    if baseline:
        source = root/"expired-source"
        source.mkdir()
        windows = [cart(source/str(i),i,app,0,(0,3,5,0,0,0)) for i in range(6)]
        (source/"plan.json").write_bytes(encode(dict(schema=SCHEMA, policy=CART, windows=windows)))
        result, pin = pack(source,root/"expired")
        assert pin == "28ffbc39a5e09635431b78f217c83730f44839f05e0b7d945875bdc8326508e0"
        assert not result["features"]
        return
    for name, count, generate, rules in (("walk",12,sample,RULES), ("cart",6,cart,CART)):
        source = root/(name+"-source")
        source.mkdir()
        windows = [generate(source/str(i),i,app,0) for i in range(count)]
        plan = dict(schema=SCHEMA, policy=rules, windows=windows)
        (source/"plan.json").write_bytes(encode(plan))
        def snapshot():
            return {p:digest(p.read_bytes()) for p in source.rglob("*") if p.is_file()}
        before = snapshot()
        folder = root/name
        result, pin = pack(source,folder)
        for filename in ("manifest.json","decisions.csv"):
            assert (folder/filename).read_bytes() == (ROOT/"examples/exchange"/name/filename).read_bytes()
        if name == "walk":
            assert pin == "eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d"
            assert [r[0] for r in result["features"]] == [0,1,2,3,5,6,8,10,11]
            negative(folder,root/"invalid",pin)
        else:
            assert pin == "926bcade295760a824d544e4678322d1f80c662caa8ed3bbebcb8e78d7553884"
            assert [r[0] for r in result["features"]] == [0,5]
            assert result["outcomes"] == dict(matched=2, missing_confirmed=1, uncertain=1, outside=1, filtered=1)
        future = root/(name+"-future-source")
        future.mkdir()
        windows = [generate(future/str(i),i,app,int(i==count-1)) for i in range(count)]
        (future/"plan.json").write_bytes(encode(dict(plan, windows=windows)))
        later = root/(name+"-future")
        changed, _ = pack(future,later)
        assert changed["features"][:-1] == result["features"][:-1]
        assert changed["features"][-1] != result["features"][-1]
        a,b = [(d/"decisions.csv").read_bytes().splitlines(True) for d in (folder,later)]
        assert a[:-1] == b[:-1] and a[-1] != b[-1] and before == snapshot()
        print("Stable early rows", count-1, "originals", len(before))
    print("Detached readers agreed, 11 refusals per reader")


if __name__ == "__main__":
    if len(sys.argv) not in (3,4) or (len(sys.argv)==4 and sys.argv[3]!="--expired"):
        sys.exit("expected OUTPUT SDK_ZIP [--expired]")
    trial(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), len(sys.argv)==4)
