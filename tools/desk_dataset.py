"""Offline multi-session Desk exchange. Explicitly request a causal cut or an audit."""
from pathlib import Path
import argparse
import re
import sys
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk, desk_clock as clock, desk_workbench as wb
from tools.desk import check,number,fields,pack,sha,decode,read
from tools.indoor_save import save

CAUSAL="kinet.tabletop-causal/1"
AUDIT="kinet.tabletop-history/1"
PLAN="kinet.tabletop-sources/1"
POLICY="desk-clock/1+review/1+group-cut/1"
MAX=4194304
IDENTITY="session group split"


def identity(s,groups,sessions):
    name=s["session"]
    for k in ("session","group"):
        check(isinstance(s[k],str) and re.fullmatch("[a-z][a-z0-9]{0,19}",s[k]),"synthetic id")
    check(name not in sessions,"duplicate session")
    sessions.add(name)
    part=s["split"]
    check(part in ("development","holdout"),"split")
    check(groups.setdefault(s["group"],part)==part,"group leakage")
    return {k:s[k] for k in IDENTITY.split()}


def state(s,t):
    start,stop=s["known_ms"],s["withdrawn_ms"]
    if start is None or start>t:
        return "unknown"
    return "withdrawn" if stop is not None and stop<=t else "active"


def produce(folder,pin,cut):
    raw=read(folder,"sources.json",65536)
    check(sha(raw)==pin,"source pin")
    plan=decode(raw)
    fields(plan,"schema sessions")
    check(plan["schema"]==PLAN and pack(plan)==raw,"expected source plan")
    check(type(plan["sessions"]) is list and 2<=len(plan["sessions"])<=16,"session count")
    number(cut,1000,64000)
    check(cut%1000==0,"whole seconds only")
    groups,sessions,plans={},set(),set()
    records,history=[],[]
    for s in plan["sessions"]:
        fields(s,IDENTITY+" clock_sha256 ledger_sha256 known_ms withdrawn_ms")
        meta=identity(s,groups,sessions)
        start,stop=s["known_ms"],s["withdrawn_ms"]
        if start is not None:
            number(start)
        if stop is not None:
            check(start is not None and number(stop)>start,"withdrawal order")
        path=folder/s["session"]
        data=wb.load(path,s["clock_sha256"])
        key=data["clocks"]["plan_sha256"]
        check(key not in plans,"duplicate raw plan")
        plans.add(key)
        check(data["width_ms"]==1000 and cut<=1000*data["windows"],"unsupported duration")
        ledger,features,events=wb.verify(data,path/"ledger.json")
        check(sha(pack(ledger))==s["ledger_sha256"],"ledger pin")
        retrospective=decode(wb.export(data,(ledger,features,events))["retrospective.json"])
        history.append(dict(s,retrospective=retrospective,clocks=data["clocks"],records=data["rows"]))
        # Bind actual canonical row/proof bytes, never whole-file hashes, in the cut.
        _,audit=desk.analyze(path,key)
        originals={desk.identity(r["record"]):r for r in audit["rows"]}
        check(len(originals)==len(data["rows"]),"row identity")
        frames=[]
        for line in features.splitlines()[:cut//1000]:
            frame=decode(line)
            t=frame["decision_ms"]
            status=state(s,t)
            items=[]
            if status=="active":
                for e in frame["samples"]:
                    origin=originals[desk.identity(e)]
                    row=origin["record"]
                    proof=dict(source=e["source"],epoch=e["epoch"],seq=e["seq"],
                               row_sha256=origin["row_sha256"],confirmed_ms=e["confirmed_ms"])
                    check(sha(pack(row))==proof["row_sha256"] and
                          sha(pack(proof))==origin["proof_sha256"],"canonical row and proof required")
                    unit=audit["plan"]["streams"][e["source"]]["epochs"][e["epoch"]]["tick_unit"]
                    items.append(dict(row=row,proof=proof,tick_unit=unit,anchors=e["anchors"],
                                      ppm=e["ppm"],capture_us=e["capture_us"]))
            frames.append(dict(decision_ms=t,status=status,items=items))
        records.append(dict(meta,known_ms=start if start is not None and start<=cut else None,
                            withdrawn_ms=stop if stop is not None and stop<=cut else None,frames=frames))
    result=dict(schema=CAUSAL,policy=POLICY,cut_ms=cut,sessions=records)
    check(len(pack(result))<=MAX,"cut too large")
    validate(result)
    audit=dict(schema=AUDIT,source_sha256=pin,causal_sha256=sha(pack(result)),sessions=history)
    check(len(pack(audit))<=MAX,"audit too large")
    return result,audit


def validate(obj):
    fields(obj,"schema policy cut_ms sessions")
    check(obj["schema"]==CAUSAL and obj["policy"]==POLICY,"causal schema required")
    cut=number(obj["cut_ms"],1000,64000)
    check(not cut%1000 and type(obj["sessions"]) is list and 2<=len(obj["sessions"])<=16)
    groups,sessions,proofs={},set(),{}
    count=0
    for s in obj["sessions"]:
        fields(s,IDENTITY+" known_ms withdrawn_ms frames")
        identity(s,groups,sessions)
        start,stop=s["known_ms"],s["withdrawn_ms"]
        if start is not None:
            number(start,0,cut)
        if stop is not None:
            check(start is not None and number(stop,start+1,cut)>start)
        check(type(s["frames"]) is list and len(s["frames"])==cut//1000)
        seen=set()
        domains={}
        anchor_set={}
        for index,f in enumerate(s["frames"],1):
            fields(f,"decision_ms status items")
            t=index*1000
            check(number(f["decision_ms"])==t and state(s,t)==f["status"],"decision/status")
            check(type(f["items"]) is list and (not f["items"] or f["status"]=="active"),"inactive")
            for x in f["items"]:
                fields(x,"row proof tick_unit anchors ppm capture_us")
                r,p=x["row"],x["proof"]
                fields(r,"source epoch seq tick value unit received_ms available_ms")
                fields(p,"source epoch seq row_sha256 confirmed_ms")
                key=desk.identity(r)
                check(key==desk.identity(p) and key not in seen,"sequence")
                seen.add(key)
                check(len(seen)<=512)
                name=r["source"]
                check(name in desk.UNITS and r["unit"]==desk.UNITS[name],"unit")
                number(r["value"],-273150 if name=="surface" else 0,10**9)
                step=desk.STEP[x["tick_unit"]]
                number(r["tick"],0,10**9//step)
                number(r["received_ms"],t-1000,t-1)
                number(r["available_ms"],r["received_ms"],t)
                number(p["confirmed_ms"],r["available_ms"],t)
                digest=sha(pack(r))
                check(digest==p["row_sha256"],"row binding")
                check(proofs.setdefault(digest,s["split"])==s["split"],"duplicate across splits")
                ppm=number(x["ppm"],0,10000)
                spec=(step,ppm)
                check(domains.setdefault(key[:2],spec)==spec,"clock domain")
                anchors=x["anchors"]
                check(type(anchors) is list and 1<=len(anchors)<=32)
                prev=-1
                for a in anchors:
                    fields(a,"source epoch tick reference_us error_us confirmed_ms")
                    check(a["source"]==name and number(a["epoch"])==r["epoch"])
                    prev=number(a["tick"],prev+1,r["tick"])
                    check(anchor_set.setdefault((name,r["epoch"],prev),a)==a,"conflicting shared anchor")
                    check(len(anchor_set)<=32,"anchor limit")
                    check(number(a["reference_us"])+number(a["error_us"],0,10**6)
                          <=1000*number(a["confirmed_ms"],0,t),"late anchor")
                o=dict(r,step_ms=step,confirmed_ms=p["confirmed_ms"])
                projected=clock.assess(o,dict(anchors=anchors,drift_ppm={name:ppm}),{name:0},t-1000,t)
                check(projected["reason"]=="included" and
                      pack(projected["capture_us"])==pack(x["capture_us"]),"unsafe projection")
                count+=1
        # Reconcile only anchors whose confirmations were already known in each frame.
        for f in s["frames"]:
            for x in f["items"]:
                r=x["row"]
                expected=[a for (name,ep,tick),a in sorted(anchor_set.items())
                          if (name,ep)==(r["source"],r["epoch"]) and tick<=r["tick"]
                          and a["confirmed_ms"]<=f["decision_ms"]]
                check(x["anchors"]==expected,"missing shared anchor")
    check(set(groups.values())=={"development","holdout"},"need both splits")
    return count


def open_cut(path,pin):
    raw=read(path.parent,path.name,MAX)
    check(sha(raw)==pin,"cut digest")
    obj=decode(raw)
    check(type(obj) is dict and obj.get("schema")==CAUSAL,"仅接受因果数据 / causal schema required")
    check(pack(obj)==raw,"noncanonical")
    validate(obj)
    return obj


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("gui")
    sub.add_parser("demo").add_argument("folder",type=Path)
    for name in ("causal","history","verify"):
        c=sub.add_parser(name)
        c.add_argument("source",type=Path)
        c.add_argument("pin")
        if name!="verify":
            c.add_argument("cut",type=int)
            c.add_argument("out",type=Path)
    a=p.parse_args()
    if a.op=="gui":
        from tools.desk_dataset_gui import launch
        launch()
    elif a.op=="demo":
        from tools.desk_dataset_sample import demo
        print(demo(a.folder))
    elif a.op=="verify":
        print("Causal records",validate(open_cut(a.source,a.pin)))
    else:
        result=produce(a.source,a.pin,a.cut)[a.op=="history"]
        raw=pack(result)
        save(a.out,raw)
        print(result["schema"],sha(raw))


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,IndexError,RecursionError,OSError) as e:
        raise SystemExit("Refused: "+(str(e) if isinstance(e,ValueError) else type(e).__name__))
