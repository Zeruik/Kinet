"""Real CLI, API, legacy readers and independent time-window checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import desk

PY=[sys.executable,"-I","-S","-B","-X","utf8"]
CLI=[*PY,ROOT/"tools/desk.py"]


def invoke(*args,reject=False):
    p=subprocess.run(args,capture_output=True,timeout=30)
    if reject:
        assert p.returncode and b"Traceback" not in p.stderr
    else:
        assert not p.returncode,p.stderr[:250]
    return p.stdout.decode().strip()


def run(work,app,sdk):
    work.mkdir()
    src=work/"sources"
    out=work/"review"
    pin=invoke(*CLI,"demo",src)
    assert pin=="c20f1508f7092382ad1046bde0d32d355b2fc07b0d80f7df711282c5bed4255d"
    original={p.name:p.read_bytes() for p in src.iterdir()}
    invoke(*CLI,"import",src,pin,out)
    invoke(*CLI,"verify",src,pin,out)
    before={p.name:p.read_bytes() for p in out.iterdir()}
    features,report=desk.analyze(src,pin)
    assert before["windows.jsonl"]==features and before["audit.json"]==desk.pack(report)
    windows=[json.loads(w) for w in features.splitlines()]
    assert [sum(len(x) for x in w["samples"].values()) for w in windows]==[4,0,3,1,0]
    assert report["reasons"]==dict(included=8,boundary=1,late=1,unknown_confirmation=1,
        missing_value=1,unknown_ready=1,invalid_time=1)
    assert report["gaps"]==[dict(source="light",epoch=0,first=2,last=2)]
    assert [r["seq"] for r in windows[0]["samples"]["light"]]==[0,1]
    assert windows[2]["samples"]["mass"][0]["epoch"]==1
    assert windows[2]["samples"]["light"][0]["confirmed_ms"]==3000
    assert [(r["source"],r["reason"]) for r in report["rows"] if r.get("window")==1]==[
        ("light","late"),("mass","unknown_confirmation"),("surface","unknown_ready")]
    assert not any(r.get("window")==4 for r in report["rows"])
    peer=["node",ROOT/"tools/desk_peer.mjs"]
    print(invoke(*peer,src,pin,out))
    invoke(*CLI,"import",src,pin,out,reject=True)
    invoke(*CLI,"import",src,"0"*64,work/"rejected",reject=True)

    def change(label,seq,value,rebind):
        files=original.copy()
        prior=next(line for line in files["light.jsonl"].splitlines(True) if json.loads(line)["seq"]==seq)
        after=desk.pack(dict(json.loads(prior),value=value))
        files["light.jsonl"]=files["light.jsonl"].replace(prior,after)
        if rebind:
            files["proofs.jsonl"]=files["proofs.jsonl"].replace(desk.sha(prior).encode(),desk.sha(after).encode())
        return variant(label,files)

    def variant(label,files):
        plan=json.loads(files["plan.json"])
        plan["proofs_sha256"]=desk.sha(files["proofs.jsonl"])
        plan["streams"]["light"]["sha256"]=desk.sha(files["light.jsonl"])
        files["plan.json"]=desk.pack(plan)
        desk.write(work/label,files)
        return work/label,desk.sha(files["plan.json"])

    future=change("future",6,777,True)
    updated=work/"updated"
    invoke(*CLI,"import",*future,updated)
    alt=(updated/"windows.jsonl").read_bytes().splitlines(True)
    base=features.splitlines(True)
    assert alt[:3]==base[:3] and alt[3]!=base[3] and alt[4]==base[4]
    print(invoke(*peer,*future,updated))
    invoke(*CLI,"verify",*future,out,reject=True)
    assert desk.analyze(*change("late",4,888,True))[0]==features
    stale=change("stale",6,999,False)
    for bad in [stale,variant("truncated",{**original,"light.jsonl":original["light.jsonl"][:-1]}),
                variant("duplicate",{**original,"proofs.jsonl":original["proofs.jsonl"]*2}),
                variant("unit",{**original,"light.jsonl":original["light.jsonl"].replace(b'"lx"',b'"g"',1)})]:
        invoke(*CLI,"import",*bad,work/"rejected",reject=True)
    assert not (work/"rejected").exists()
    swapped=work/"swapped"
    desk.write(swapped,{**before,"windows.jsonl":b"".join(alt)})
    invoke(*CLI,"verify",src,pin,swapped,reject=True)
    assert hashlib.sha256(app.read_bytes()).hexdigest()=="d4c1e6bff777c1b81e287cf6df8e22246245445c8146165b16b845ac5a275d2b"
    legacy=work/"climate"
    invoke(*PY,app,"observations","demo",legacy)
    csv=legacy/"observations.csv"
    mapping=legacy/"mapping.json"
    reply=json.loads(invoke(*PY,app,"observations","review",csv,mapping,desk.sha(csv.read_bytes()),
                            desk.sha(mapping.read_bytes()),work/"climate-result"))
    assert reply["features.jsonl"]=="c7df0d2045dce3a1934bed53b81eff8fcce9a266ea979a62d770e2f30085f276"
    invoke(*PY,app,"observations","review",src/"light.jsonl",src/"plan.json",
           desk.sha(original["light.jsonl"]),pin,work/"wrong-climate",reject=True)
    assert desk.sha(sdk.read_bytes())=="b695dd836c9fbb92247115880c082a260ce516a9dbfa30c8abb7c69f6ec8b1aa"
    with zipfile.ZipFile(sdk) as z:
        reader=work/"exchange.pyz"
        reader.write_bytes(z.read(reader.name))
    walk=ROOT/"examples/exchange/walk"
    assert len(json.loads(invoke(*PY,reader,"verify",walk,
        "eee159eac737854f75022dd5c7a7450d5ab0062adc9e4cf237fa49b1d5173b3d"))["features"])==9
    desk.write(work/"wrong",{"manifest.json":before["audit.json"],"decisions.csv":features})
    invoke(*PY,reader,"verify",work/"wrong",desk.sha(before["audit.json"]),reject=True)
    assert original=={p.name:p.read_bytes() for p in src.iterdir()}
    assert before=={p.name:p.read_bytes() for p in out.iterdir()}
    print("Desk confirmed 4/0/3/1/0, late and future controls, legacy 0.10 + 0.11, preserved inputs")


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
