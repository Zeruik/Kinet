"""Synthetic Desk clock review: hand oracle, end-to-end CLI, JS and replay checks."""
from pathlib import Path
from statistics import mean
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import desk_clock as clock
from tools.desk import analyze,decode,pack,sha,write

PIN="f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e"
CLI=[sys.executable,"-I","-S","-B","-X","utf8",ROOT/"tools/desk_clock.py"]
ZERO=dict(light=0,mass=0,surface=0)
WIDE=dict(ZERO,light=30000)


def call(*args,reject=False):
    result=subprocess.run(args,capture_output=True,timeout=45)
    if reject:
        assert result.returncode and b"Traceback" not in result.stderr
    else:
        assert result.returncode==0,result.stderr[:200]
    return result.stdout.strip().decode()


def js(data,margin):
    script="""import {project,canonical} from './tools/desk_projection.mjs'
import fs from 'node:fs'
const {d,m}=JSON.parse(fs.readFileSync(0))
process.stdout.write(canonical(project(d,m)))"""
    return subprocess.check_output(["node","--input-type=module","-e",script],
                                   input=pack(dict(d=data,m=margin)),cwd=ROOT,timeout=30)


def counts(result):
    return [sum(e["reason"]=="included" for e in f["events"]) for f in result["frames"]]


def cross(data,margin):
    result=clock.evaluate(data,margin)
    assert pack(result)==js(data,margin)
    return result


def run(root):
    root.mkdir()
    src=root/"sources"
    assert call(*CLI,"demo",src)==PIN
    original={p.name:p.read_bytes() for p in src.iterdir()}
    call(*CLI,"open",src,PIN,root/"view")
    data=clock.inputs(src,PIN)
    base=cross(data,ZERO)
    wide=cross(data,WIDE)
    assert counts(base)==[4,0,2,1,0] and counts(wide)==[4,0,1,1,0]
    frames=base["frames"]
    assert [r["reason"] for r in frames[1]["events"]]==[
        "boundary","pending_confirmation","pending_confirmation","pending_ready"]
    assert frames[1]["events"][0]["capture_us"]==[995904,1000096]
    assert frames[2]["events"][1]["reason"]=="no_anchor"
    assert frames[2]["events"][0]["confirmed_ms"]==3000
    assert frames[3]["events"][1]["reason"]=="missing_value"
    assert frames[3]["events"][2]["reason"]=="invalid_time"
    assert not frames[4]["events"]
    assert all("value" not in r for f in frames for r in f["events"] if r["reason"]!="included")

    # Known synthetic truth, isolated from both estimators. Compare the same rows.
    (_,old)=analyze(src,data["clocks"]["plan_sha256"])
    assert old["reasons"]["included"]==8
    fixed={(r["source"],r["record"]["epoch"],r["record"]["seq"]):r["capture_ms"] for r in old["rows"]}
    errors=[]
    for f in frames:
        for r in f["events"]:
            if r["capture_us"] is None:
                continue
            tick=r["tick"]
            truth={"light":(tick-100)*1002,"surface":300000+tick*1000000,
                   "mass":2000000+tick*999 if r["epoch"] else 20000+tick*10000}[r["source"]]
            lo,hi=r["capture_us"]
            assert lo<=truth<=hi
            a,b=fixed[r["source"],r["epoch"],r["seq"]]
            errors.append((abs((a+b)*500-truth),abs((lo+hi)/2-truth),hi-lo))
    assert len(errors)==13
    print("Synthetic only: paired rows, mean absolute midpoint error us (fixed, bounded), maximum span us",
          len(errors),*[round(mean(v),2) for v in list(zip(*errors))[:2]],max(x[2] for x in errors))
    assert not any(r["source"]=="mass" and r["epoch"]==1 and r["reason"]=="included"
                   for f in frames for r in f["events"])
    def variant(label,index,**changes):
        obj=decode(original["clocks.json"])
        obj["anchors"][index].update(changes)
        cfg=pack(obj)
        dest=root/label
        write(dest,{**original,"clocks.json":cfg})
        return clock.inputs(dest,sha(cfg))
    timely=cross(variant("on-time",-1,confirmed_ms=3000),ZERO)
    assert counts(timely)==[4,0,3,1,0]
    missing=cross(variant("missing",-1,confirmed_ms=None),ZERO)
    assert counts(missing)==[4,0,2,1,0]
    conflict=cross(variant("conflict",3,reference_us=3090000),ZERO)
    assert conflict["frames"][3]["events"][0]["reason"]=="conflict"
    assert pack(frames[:3])==pack(conflict["frames"][:3])
    unknown=cross(variant("late-anchor",3,confirmed_ms=4001),ZERO)
    assert pack(frames[:3])==pack(unknown["frames"][:3])
    assert "confirmed_ms" not in frames[1]["events"][1]
    # Rebind a later record and its detached proof. Rebind all envelope digests too.
    changed=original.copy()
    raw=changed["light.jsonl"]
    line=raw.splitlines(True)[-1]
    alt=pack(dict(decode(line),value=900))
    changed["light.jsonl"]=raw.replace(line,alt)
    changed["proofs.jsonl"]=changed["proofs.jsonl"].replace(sha(line).encode(),sha(alt).encode())
    plan=decode(changed["plan.json"])
    plan["proofs_sha256"]=sha(changed["proofs.jsonl"])
    plan["streams"]["light"]["sha256"]=sha(changed["light.jsonl"])
    changed["plan.json"]=pack(plan)
    cfg=pack(dict(decode(changed["clocks.json"]),plan_sha256=sha(changed["plan.json"])))
    changed["clocks.json"]=cfg
    write(root/"future",changed)
    future=cross(clock.inputs(root/"future",sha(cfg)),ZERO)
    assert pack(future["frames"][:3])==pack(frames[:3]) and future["frames"][3]!=frames[3]
    (root/"other.json").write_bytes(pack(future))
    path=root/"expected.json"
    path.write_bytes(pack(wide))
    digest=call(*CLI,"verify",src,PIN,path,root/"checked")
    output=(root/"checked/features.jsonl").read_bytes()
    assert digest==sha(output) and len(output.splitlines())==5
    assert [len(decode(x)["samples"]) for x in output.splitlines()]==[4,0,1,1,0]
    for i,invalid in enumerate([dict(wide,confirmed=False),dict(wide,schema="kinet.desk-approval/2"),
                               dict(wide,extra_ppm=ZERO),dict(wide,extra_ppm=dict(ZERO,mass=-1)),base|{"frames":[]},future]):
        bad=root/f"bad{i}.json"
        bad.write_bytes(pack(invalid))
        call(*CLI,"verify",src,PIN,bad,root/"refused",reject=True)
    call(*CLI,"verify",src,PIN,src/"plan.json",root/"refused",reject=True)
    call(*CLI,"open",src,"0"*64,root/"refused",reject=True)
    assert not (root/"refused").exists()
    assert original=={p.name:p.read_bytes() for p in src.iterdir()}
    print("Clock frames 4/0/2/1/0 and 4/0/1/1/0, 3000 vs 3001, conflict, future controls, preserved sources",digest)


if __name__=="__main__":
    run(Path(sys.argv[1]))
