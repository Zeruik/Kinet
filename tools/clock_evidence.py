"""Kinet synthetic indoor evidence. No networking, actuation or timestamp inference."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

MAX=2**53-1
SESSION="0123456789abcdef"*2
SCOPE="session reader epoch"


def need(ok,why):
    if not ok:
        raise ValueError(why)


def pack(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")


def sha(b):
    return sha256(b).hexdigest()


def number(v,lo=0,hi=MAX):
    need(type(v) is int and lo<=v<=hi,"数值越界或类型不符 / integer")
    return v


def fields(obj,keys):
    need(type(obj) is dict and set(obj)==set(keys.split()),"字段或版本错误 / fields")


def scope(obj,expected):
    for k,v in expected.items():
        need(type(obj[k]) is type(v) and obj[k]==v,"绑定不一致 / "+k)


def bounds(m,t):
    d=t-m["origin"]
    need(0<=d<=m["end"]-m["origin"],"outside calibration")
    margin=(d*m["ppm"]+999999)//1000000
    return [m["lower"]+d-margin,number(m["upper"]+d+margin)]


def audit(raw,pin,session,reader,decision):
    need(len(raw)<=65536 and sha(raw)==pin,"原件摘要不符 / digest")
    number(decision)
    try:
        obj=json.loads(raw.decode("ascii"))
        need(pack(obj)==raw,"非规范编码 / canonical")
    except (UnicodeError,RecursionError,json.JSONDecodeError) as exc:
        raise ValueError("编码错误 / JSON") from exc
    fields(obj,SCOPE+" schema mapping rows")
    need(obj["schema"]=="kinet.indoor-evidence/1","不支持的版本 / schema")
    need(re.fullmatch("[0-9a-f]{32}",session) and reader in ("desk-a","desk-b"),"session / reader")
    binding=dict(session=session,reader=reader,epoch=number(obj["epoch"],1))
    scope(obj,binding)
    m=obj["mapping"]
    if m is not None:
        fields(m,SCOPE+" clock target source origin end lower upper known ppm")
        scope(m,binding)
        need(m["clock"]=="local_ns" and m["target"]=="sim_ns","时钟域错误 / clock")
        need(isinstance(m["source"],str) and re.fullmatch("synthetic-[a-z0-9-]{1,32}",m["source"]),"source")
        number(m["known"])
        number(m["ppm"],0,10000)
        number(m["end"],number(m["origin"])+1)
        number(m["upper"],number(m["lower"]))
        bounds(m,m["end"])
    rows=obj["rows"]
    need(type(rows) is list and 1<=len(rows)<=64,"row count")
    review=[]
    features=[]
    for seq,row in enumerate(rows,1):
        fields(row,"seq unit value capture visible receipt")
        need(number(row["seq"])==seq,"序号错误 / sequence")
        need(row["unit"] in ("mC","m%RH"),"unit")
        number(row["value"],-273150 if row["unit"]=="mC" else 0,100000)
        number(row["visible"],number(row["capture"]))
        source={k:v for k,v in row.items() if k!="receipt"}
        r=row["receipt"]
        intervals={}
        reason="missing_receipt"
        if r is not None:
            fields(r,SCOPE+" row_sha256 received processed ready confirmed")
            scope(r,binding)
            need(r["row_sha256"]==sha(pack(source)),"记录不匹配 / row digest")
            stages=("received","processed","ready")
            stamps=[r[k] for k in stages if r[k] is not None]
            for t in stamps:
                number(t)
            need(stamps==sorted(stamps),"时钟倒退 / stage order")
            if r["confirmed"] is not None:
                number(r["confirmed"])
            if m is None:
                reason="unknown_mapping"
            elif any(not m["origin"]<=t<=m["end"] for t in stamps):
                reason="outside_mapping"
            else:
                intervals={k:bounds(m,r[k]) for k in stages if r[k] is not None}
                missing=next((k for k in (*stages,"confirmed") if r[k] is None),None)
                if missing:
                    reason="missing_"+missing
                elif m["known"]>decision:
                    reason="mapping_late"
                elif intervals["received"][0]<row["visible"]:
                    reason="visibility_conflict"
                elif intervals["ready"][1]>decision:
                    reason="ready_uncertain" if intervals["ready"][0]<=decision else "ready_late"
                elif intervals["ready"][1]>r["confirmed"]:
                    reason="confirmation_conflict"
                elif r["confirmed"]>decision:
                    reason="confirmation_late"
                else:
                    reason="eligible"
                    features.append(dict(source,ready_interval=intervals["ready"],confirmed=r["confirmed"]))
        review.append(dict(seq=seq,reason=reason,intervals=intervals))
    window=dict(binding,schema="kinet.indoor-window/1",decision=decision,features=features)
    return dict(schema="kinet.indoor-review/1",input_sha256=pin,mapping=m,
                review=review,window=window,window_sha256=sha(pack(window)))


def read(path,limit=65536):
    p=Path(path)
    need(p.is_file() and not p.is_symlink(),"regular file required")
    with p.open("rb") as f:
        data=f.read(limit+1)
    need(len(data)<=limit,"size limit")
    return data


def save(path,data):
    with Path(path).open("xb") as f:
        f.write(data)


def fixture():
    b=dict(session=SESSION,reader="desk-a",epoch=1)
    m=dict(b,source="synthetic-room",clock="local_ns",target="sim_ns",origin=1000000,
           end=20000000,lower=2000000,upper=2000100,ppm=100,known=2500000)
    rows=[]
    for seq,(ready,confirmed) in enumerate([(3000000,4100000),(4000000,6000001),
            (5000000,6100000),(None,5500000),(6000000,None),(3500000,6000000)],1):
        row=dict(seq=seq,unit="mC" if seq%2 else "m%RH",value=20000*seq if seq<3 else 25000,
                 capture=seq*100000,visible=seq*100000+20000)
        row["receipt"]=None if seq==5 else dict(b,row_sha256=sha(pack(row)),received=1500000,
                                              processed=2000000,ready=ready,confirmed=confirmed)
        rows.append(row)
    return dict(b,schema="kinet.indoor-evidence/1",mapping=m,rows=rows)


def main():
    p=argparse.ArgumentParser()
    cmds=p.add_subparsers(dest="op",required=True)
    cmds.add_parser("demo").add_argument("file")
    cmds.add_parser("gui")
    for name in ("review","verify","window"):
        c=cmds.add_parser(name)
        for key in ("file","pin","session","reader","decision","report"):
            c.add_argument(key)
        c.add_argument("--accept-bounds",action="store_true",required=True)
    a=p.parse_args()
    if a.op=="demo":
        raw=pack(fixture())
        save(a.file,raw)
        print(sha(raw),SESSION,"desk-a 6000000")
    elif a.op=="gui":
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from tools.clock_evidence_gui import launch
        launch()
    else:
        r=audit(read(a.file),a.pin,a.session,a.reader,int(a.decision))
        if a.op=="verify":
            need(read(a.report,131072)==pack(r),"保存结果不一致 / report mismatch")
        elif a.op=="window":
            save(a.report,pack(r["window"]))
        else:
            save(a.report,pack(r))
        print(a.op,r["window_sha256"],*(x["reason"] for x in r["review"]))


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError) as exc:
        raise SystemExit("Refused: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
