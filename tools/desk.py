"""Offline, read-only source join for a synthetic tabletop experiment."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.desk_view import render

UNITS = {"light":"lx", "mass":"g", "surface":"mCel"}
STEP = {"ms":1, "cs":10, "s":1000}
PLAN = "kinet.desk/1"
LIMIT = 1048576


def check(ok, msg="invalid desk record"):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pack(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def unique(items):
    check(len(items)==len(dict(items)), "duplicate field")
    return dict(items)


def fields(obj, names):
    check(type(obj) is dict and set(obj)==set(names.split()),"unexpected fields")


def number(n, lo=0, hi=10**12):
    check(type(n) is int and lo<=n<=hi,"integer outside profile")
    return n


def read(folder,name,limit=LIMIT):
    path=folder/name
    check(not folder.is_symlink() and path.is_file() and not path.is_symlink(),"need a regular file")
    with path.open("rb") as f:
        b=f.read(limit+1)
    check(len(b)<=limit,"file too large")
    return b


def decode(b):
    return json.loads(b.decode("utf8"),object_pairs_hook=unique)


def lines(raw):
    check(not raw or raw.endswith(b"\n"),"truncated stream")
    for i,line in enumerate(raw.split(b"\n")[:-1],1):
        check(i<=4096 and len(line)<=2048,"line limit")
        yield i,decode(line),sha(line+b"\n")


def plan(raw):
    p=decode(raw)
    fields(p,"schema reference width_ms windows streams proofs_sha256")
    check(p["schema"]==PLAN and p["reference"]=="elapsed_ms")
    number(p["width_ms"],1,10**6)
    number(p["windows"],1,128)
    fields(p["streams"],"light mass surface")
    for name,s in p["streams"].items():
        fields(s,"unit epochs sha256")
        check(s["unit"]==UNITS[name] and type(s["epochs"]) is list and 1<=len(s["epochs"])<=16)
        for e in s["epochs"]:
            fields(e,"tick_unit offset_ms error_ms")
            check(e["tick_unit"] in STEP)
            number(e["offset_ms"],-10**12)
            number(e["error_ms"],0,p["width_ms"])
    return p


def identity(obj):
    return obj["source"],number(obj["epoch"],0,15),number(obj["seq"])


def analyze(folder, pin):
    """Recompute eligible windows and a separate retrospective evidence graph."""
    folder=Path(folder)
    data=read(folder,"plan.json",65536)
    check(sha(data)==pin,"plan digest mismatch")
    p=plan(data)
    width=p["width_ms"]
    windows=[dict(start_ms=i*width,decision_ms=(i+1)*width,
                  samples={k:[] for k in UNITS}) for i in range(p["windows"])]
    proofs=read(folder,"proofs.jsonl")
    check(sha(proofs)==p["proofs_sha256"],"proof file mismatch")
    pending={}
    for i,obj,digest in lines(proofs):
        fields(obj,"source epoch seq row_sha256 confirmed_ms")
        key=identity(obj)
        check(key not in pending,"duplicate confirmation")
        pending[key]=(i,number(obj["confirmed_ms"]),obj["row_sha256"],digest)
    audit=[]
    gaps=[]
    for name,unit in UNITS.items():
        spec=p["streams"][name]
        raw=read(folder,name+".jsonl")
        check(sha(raw)==spec["sha256"],"source digest mismatch")
        seen=set()
        for i,obj,digest in lines(raw):
            fields(obj,"source epoch seq tick unit value received_ms available_ms")
            key=identity(obj)
            _,epoch,seq=key
            check(key[0]==name and epoch<len(spec["epochs"]) and obj["unit"]==unit,"wrong source, epoch or unit")
            check(key not in seen,"duplicate observation")
            seen.add(key)
            clock=spec["epochs"][epoch]
            center=number(obj["tick"])*STEP[clock["tick_unit"]]+clock["offset_ms"]
            lo,hi=center-clock["error_ms"],center+clock["error_ms"]
            rx=number(obj["received_ms"])
            ready=obj["available_ms"]
            if ready is not None:
                number(ready)
            value=obj["value"]
            if value is not None:
                number(value,-273150 if name=="surface" else 0,10**9)
            evidence=pending.pop(key,None)
            proof=None
            row=dict(source=name,line=i,row_sha256=digest,record=obj,capture_ms=[lo,hi])
            if evidence:
                j,proof,link,h=evidence
                check(link==digest,"confirmation references different bytes")
                row.update(proof_line=j,proof_sha256=h)
            row["confirmed_ms"]=proof
            idx=lo//width
            if 0<=idx<len(windows):
                row["window"]=idx
            if lo<0 or hi>rx or (ready is not None and ready<rx) or (proof is not None and proof<(ready if ready is not None else rx)):
                reason="invalid_time"
            elif idx>=len(windows):
                reason="outside"
            elif hi>=windows[idx]["decision_ms"]:
                reason="boundary"
            elif value is None:
                reason="missing_value"
            elif ready is None:
                reason="unknown_ready"
            elif proof is None:
                reason="unknown_confirmation"
            elif ready>windows[idx]["decision_ms"]:
                reason="not_ready"
            elif proof>windows[idx]["decision_ms"]:
                reason="late"
            else:
                reason="included"
                windows[idx]["samples"][name].append(dict(epoch=epoch,seq=seq,unit=unit,value=value,
                    capture_ms=[lo,hi],received_ms=rx,available_ms=ready,confirmed_ms=proof))
            row["reason"]=reason
            audit.append(row)
        for epoch in range(len(spec["epochs"])):
            ids=sorted(k[2] for k in seen if k[1]==epoch)
            for a,b in zip(ids,ids[1:]):
                if b>a+1:
                    gaps.append(dict(source=name,epoch=epoch,first=a+1,last=b-1))
    check(not pending,"unmatched confirmation")
    summary=[]
    for w in windows:
        for samples in w["samples"].values():
            samples.sort(key=lambda r:(r["capture_ms"],r["epoch"],r["seq"]))
        w["schema"]="kinet.desk-window/1"
        summary.append(dict(counts={k:len(v) for k,v in w["samples"].items()},sha256=sha(pack(w))))
    features=b"".join(map(pack,windows))
    report=dict(schema="kinet.desk-audit/1",plan=p,plan_sha256=pin,features_sha256=sha(features),
                windows=summary,gaps=gaps,rows=audit,reasons=dict(Counter(r["reason"] for r in audit)))
    return features,report


def demo():
    sources={}
    files={}
    proofs=[]
    def add(name,clocks,entries):
        raw=b""
        for ep,seq,tick,val,rx,ready,confirmed in entries:
            obj=dict(source=name,unit=UNITS[name],epoch=ep,seq=seq,tick=tick,value=val,
                     received_ms=rx,available_ms=ready)
            line=pack(obj)
            raw+=line
            if confirmed is not None:
                proofs.append(pack(dict(source=name,epoch=ep,seq=seq,row_sha256=sha(line),confirmed_ms=confirmed)))
        files[name+".jsonl"]=raw
        sources[name]=dict(unit=UNITS[name],sha256=sha(raw),
            epochs=[dict(tick_unit=t,offset_ms=o,error_ms=e) for t,o,e in clocks])
    add("light",[("ms",-100,5)],[
        (0,1,300,380,215,241,255),(0,0,200,350,225,230,260),(0,3,1098,410,1010,1020,1030),
        (0,4,1300,420,1210,1230,2001),(0,5,2300,460,2210,2230,3000),(0,6,3200,490,3110,3140,3200)])
    add("mass",[("cs",20,2),("ms",2000,3)],[
        (0,0,23,120,260,265,270),(0,1,143,130,1460,1470,None),
        (1,0,250,140,2260,2270,2280),(1,1,1250,None,3260,3270,3280)])
    add("surface",[("s",300,10)],[
        (0,0,0,21400,320,350,410),(0,1,1,21500,1320,None,1440),
        (0,2,2,21600,2320,2360,2370),(0,3,3,21700,3290,3330,3400)])
    files["proofs.jsonl"]=b"".join(reversed(proofs))
    files["plan.json"]=pack(dict(schema=PLAN,reference="elapsed_ms",width_ms=1000,windows=5,
                                 streams=sources,proofs_sha256=sha(files["proofs.jsonl"])))
    return files


def write(folder,files):
    folder.mkdir()
    for name,data in files.items():
        with (folder/name).open("xb") as f:
            f.write(data)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    cmds=ap.add_subparsers(dest="cmd",required=True)
    cmds.add_parser("demo").add_argument("folder",type=Path)
    for action in ("import","verify"):
        cmd=cmds.add_parser(action)
        cmd.add_argument("folder",type=Path)
        cmd.add_argument("pin")
        cmd.add_argument("out",type=Path)
    a=ap.parse_args()
    if a.cmd=="demo":
        files=demo()
        write(a.folder,files)
        print(sha(files["plan.json"]))
        return
    features,report=analyze(a.folder,a.pin)
    files={"audit.json":pack(report),"windows.jsonl":features,"timeline.html":render(report)}
    if a.cmd=="import":
        write(a.out,files)
    else:
        for name,data in files.items():
            check(read(a.out,name,12*LIMIT)==data,"output mismatch")
    print(json.dumps(dict(features_sha256=sha(features),reasons=report["reasons"])))


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
        sys.exit("Desk input or destination rejected: "+(str(exc) if type(exc) is ValueError else type(exc).__name__))
