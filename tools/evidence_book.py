"""Versioned synthetic evidence. Rebuild only the prefix known at the decision."""
import argparse
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.clock_evidence import (audit,fixture,fields,scope,pack,sha,read,
                                  need,number,SCOPE,SESSION)

from tools.indoor_save import save

LIMIT=131072


def sample():
    base=fixture()
    binding={k:base[k] for k in SCOPE.split()}
    changes=[]
    head=sha(pack(base))

    def add(t,op,seq,replacement):
        nonlocal head
        change=dict(binding,previous=head,at=t,op=op,seq=seq,replacement=replacement)
        changes.append(change)
        head=sha(pack(change))

    add(6200000,"withdraw",1,None)
    add(6300000,"calibrate",0,dict(base["mapping"],known=6300000,upper=2200000))
    add(6500000,"correct",1,dict(base["rows"][0]["receipt"],confirmed=6500000))
    add(6600000,"suspend",0,None)
    add(7000000,"calibrate",0,dict(base["mapping"],known=7000000,upper=2000020))
    return dict(schema="kinet.indoor-book/1",base=base,changes=changes)


def parse(raw,pin):
    need(0<len(raw)<=LIMIT and sha(raw)==pin,"独立摘要不符 / pin")
    try:
        book=json.loads(raw.decode("ascii"))
        need(pack(book)==raw,"非规范输入 / canonical")
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise ValueError("JSON") from exc
    fields(book,"schema base changes")
    need(book["schema"]=="kinet.indoor-book/1","错误版本 / schema")
    need(type(book["changes"]) is list and len(book["changes"])<=64,"change limit")
    return book


def evaluate(raw,pin,session,reader,t):
    book=parse(raw,pin)
    base=book["base"]
    first=pack(base)
    origin=head=sha(first)
    result=audit(first,origin,session,reader,t)
    binding={k:base[k] for k in SCOPE.split()}
    committed=head
    timeline=[]
    withdrawn={}
    suspended=False
    last=-1
    # Validate the entire chain. Never feed a later snapshot into the selected cut.
    for change in book["changes"]:
        fields(change,SCOPE+" previous at op seq replacement")
        scope(change,binding)
        need(change["previous"]==head,"修订链断裂 / previous")
        last=number(change["at"],last+1)
        seq=number(change["seq"],0,len(base["rows"]))
        op=change["op"]
        value=change["replacement"]
        if seq:
            row=base["rows"][seq-1]
            if op=="withdraw":
                need(value is None and row["receipt"] is not None,"撤回目标不存在 / withdrawal")
            else:
                need(op=="correct" and type(value) is dict and
                     number(value.get("confirmed"))==last,"修订确认不可倒填 / confirmation")
            row["receipt"]=value
        else:
            if op=="suspend":
                need(value is None and base["mapping"] is not None,"无可撤回映射 / suspension")
            else:
                need(op=="calibrate" and type(value) is dict and
                     number(value.get("known"))==last,"映射生效时间错误 / calibration")
            base["mapping"]=value
        head=sha(pack(change))
        snapshot=pack(base)
        checked=audit(snapshot,sha(snapshot),session,reader,t)
        if last>t:
            continue
        committed=head
        result=checked
        if seq:
            if value is None:
                withdrawn[seq]=last
            else:
                withdrawn.pop(seq,None)
        else:
            suspended=value is None
        timeline.append(dict(at=last,op=op,seq=seq,head=head))
    # Reconstruct explanations from the active prefix only.
    active=book["changes"][:len(timeline)]
    for fact,source in zip(result["review"],json.loads(first)["rows"]):
        n=fact["seq"]
        event=next((c for c in reversed(active) if c["seq"]==n),None)
        receipt=event["replacement"] if event else source["receipt"]
        fact.update(confirmed=receipt["confirmed"] if receipt else None,
                    changed=event["at"] if event else None)
        if n in withdrawn:
            fact["reason"]="withdrawn"
        elif suspended and receipt:
            fact["reason"]="mapping_suspended"
    return dict(schema="kinet.indoor-lock/1",base_sha256=origin,head=committed,
                timeline=timeline,assessment=result)


def verify(raw,pin,session,reader,saved):
    try:
        t=json.loads(saved.decode("ascii"))["assessment"]["window"]["decision"]
    except (ValueError,KeyError,TypeError,RecursionError) as exc:
        raise ValueError("锁窗格式错误 / lock") from exc
    past=evaluate(raw,pin,session,reader,t)
    need(pack(past)==saved,"旧锁窗与历史不一致 / prefix changed")
    return past


def extend(raw,pin,session,reader,t,saved):
    prior=verify(raw,pin,session,reader,saved)
    need(t>prior["assessment"]["window"]["decision"],"必须晚于旧锁窗 / order")
    return evaluate(raw,pin,session,reader,t)


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("gui")
    sub.add_parser("demo").add_argument("output")
    for name in ("lock","extend","verify","window"):
        c=sub.add_parser(name)
        for k in ("book","pin","session","reader"):
            c.add_argument(k)
        if name!="lock":
            c.add_argument("prior")
        if name in ("extend","lock"):
            c.add_argument("decision",type=int)
        if name!="verify":
            c.add_argument("output")
        c.add_argument("--accept-bounds",required=True,action="store_true")
    a=p.parse_args()
    if a.op=="demo":
        data=pack(sample())
        save(a.output,data)
        print(sha(data),SESSION,"desk-a")
        return
    if a.op=="gui":
        from tools.evidence_book_gui import launch
        launch()
        return
    args=[read(a.book,LIMIT),a.pin,a.session,a.reader]
    if a.op=="lock":
        result=evaluate(*args,a.decision)
    elif a.op=="extend":
        result=extend(*args,a.decision,read(a.prior,LIMIT))
    else:
        result=verify(*args,read(a.prior,LIMIT))
    review=result["assessment"]
    if a.op!="verify":
        save(a.output,pack(review["window"] if a.op=="window" else result))
    print("decision",review["window"]["decision"],"head",result["head"])
    for row in review["review"]:
        print(row["seq"],row["reason"],"changed",row["changed"],"confirmed",row["confirmed"],
              "ready",row["intervals"].get("ready"))
    print("mapping",review["mapping"],"history",[(x["at"],x["op"],x["seq"]) for x in result["timeline"]])


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError) as exc:
        raise SystemExit("Refused: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
