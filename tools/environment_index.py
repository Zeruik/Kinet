"""K58. Detached page directory and scoped reads of closed K57 observations."""
import argparse
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.environment_pages import (guard_output, ERRORS, UNITS, SIZE, LIMIT, check, decode, fields,
    number, pack, parse, read, rows, save, scan, sha, unpack)

VERSION="kinet.environment-index/1"


def outside(path,*roots):
    guard_output(path)
    for root in roots:
        check(not path.resolve().is_relative_to(root.resolve()),"choose a separate destination")


def inventory(store,pin):
    data=read(store,"archive.json",32768)
    header=decode(data)
    fields(header,"schema codec manifest")
    codec=header["codec"]
    check(pack(header)==data and header["schema"]=="kinet.environment-store/1"
          and codec in ("plain","zlib"),"unrecognized store")
    p=parse(pack(header["manifest"]),pin)
    names=[f"{i:04}.page" for i in range(len(p["pages"]))]
    present={}
    debris=0
    for f in store.iterdir():
        check(not f.is_symlink() and f.is_file(),"unexpected entry")
        if f.name in names:
            present[f.name]=f.stat().st_size
        elif re.fullmatch(r"\.kinet-[a-z0-9_]+\.partial",f.name):
            debris+=1
        else:
            check(f.name=="archive.json","unexpected entry")
    return p,codec,[present.get(k) for k in names],debris


def page(store,p,codec,i):
    raw=read(store,f"{i:04}.page",LIMIT+128)
    payload=unpack(raw,codec)
    start=i*SIZE
    yield from rows(payload,p["pages"][i],start,min(SIZE,p["count"]-start))


def directory(store,pin,prior=None):
    p,codec,sizes,debris=inventory(store,pin)
    entries=[]
    result=dict(schema=VERSION,manifest=pin,codec=codec,state="complete",verified=0,
                total=p["count"],pages=entries)
    for i,n in enumerate(sizes):
        if n is None:
            result["state"]="gap" if any(x is not None for x in sizes[i+1:]) else "partial"
            break
        bounds={}
        try:
            for r in page(store,p,codec,i):
                if r["visible"] is None or r["value"] is None:
                    continue
                t,v=r["capture"],r["visible"]
                a=bounds.setdefault(r["source"],[t,t,v])
                a[:]=min(a[0],t),max(a[1],t),min(a[2],v)
        except ERRORS:
            result["state"]="damaged"
            break
        entries.append(dict(size=n,bounds=bounds))
        result["verified"]=min(p["count"],(i+1)*SIZE)
    if prior is not None:
        check(prior["codec"]==codec and prior["total"]==p["count"],"checkpoint scope mismatch")
        for i,entry in enumerate(prior["pages"]):
            if i>=len(entries):
                if sizes[i] is None or sizes[i]<entry["size"]:
                    result["state"]="truncated"
                break
            check(entries[i]==entry,"checkpoint differs")
    return result,debris


def load(path,digest,pin):
    raw=read(path.parent,path.name,131072)
    check(sha(raw)==digest,"independent checkpoint digest mismatch")
    obj=decode(raw)
    fields(obj,"schema manifest codec state verified total pages")
    check(pack(obj)==raw and obj["schema"]==VERSION and obj["manifest"]==pin
          and obj["state"] in ("complete","partial") and obj["codec"] in ("plain","zlib"),
          "checkpoint scope")
    n=number(obj["total"],1,65536)
    count=number(obj["verified"],0,n)
    check((count==n)==(obj["state"]=="complete") and (count==n or count%SIZE==0),
          "inconsistent prefix")
    check(type(obj["pages"]) is list and len(obj["pages"])==(count+SIZE-1)//SIZE,"page count")
    for item in obj["pages"]:
        fields(item,"size bounds")
        number(item["size"],1,LIMIT+128)
        check(type(item["bounds"]) is dict and set(item["bounds"])<=set(UNITS),"source")
        for b in item["bounds"].values():
            check(type(b) is list and len(b)==3,"range")
            number(b[1],number(b[0]))
            number(b[2],b[0])
    return obj


def inspect(store,pin,out=None,prior=None):
    index,debris=directory(store,pin,prior)
    summary={k:v for k,v in index.items() if k!="pages"}
    summary["temporary_files"]=debris
    if out and index["state"] in ("complete","partial"):
        outside(out,store)
        raw=pack(index)
        save(out,raw)
        summary["checkpoint"]=sha(raw)
    return summary


def query(store,pin,group,session,source,start,end,at,index=None):
    p,codec,sizes,debris=inventory(store,pin)
    check((group,session)==(p["group"],p["session"]) and source in UNITS,"scope mismatch")
    number(at,number(end,number(start)))
    check(all(sizes),"missing page")
    if index is not None:
        check(index["state"]=="complete" and index["total"]==p["count"] and
              index["codec"]==codec and [x["size"] for x in index["pages"]]==sizes,
              "incomplete, stale or truncated")
    items=[]
    checked=[]
    for i in range(len(sizes)):
        if index is not None:
            b=index["pages"][i]["bounds"].get(source)
            if not b or b[0]>end or b[1]<start or b[2]>at:
                continue
        for r in page(store,p,codec,i):
            if (r["source"]==source and start<=r["capture"]<=end and
                    r["visible"] is not None and r["visible"]<=at and r["value"] is not None):
                check(len(items)<512,"narrow selection to 512 records")
                items.append(r)
        checked.append(i)
    data=dict(schema="kinet.environment-selection/1",group=group,session=session,source=source,
              unit=UNITS[source],clock=p["clock"],start=start,end=end,at=at,items=items)
    return dict(data=data,checked=checked,pages=len(sizes),temporary_files=debris,
                integrity="complete" if len(checked)==len(sizes) else "unchecked pages unknown")


def restore(store,pin,original,dest):
    outside(dest,store,original)
    check(not dest.exists(),"restore requires a new directory")
    # Trust only the independently pinned original. No source files from the damaged store.
    parse(read(original,"manifest.json",32768),pin)
    dest.mkdir()
    for event in scan(dest,pin,original,"plain"):
        pass
    check(event["state"]=="complete","incomplete copy")
    return inspect(dest,pin)


def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest="op",required=True)
    sub.add_parser("gui")
    for name in ("inspect","query","restore"):
        c=sub.add_parser(name)
        c.add_argument("store",type=Path)
        c.add_argument("pin")
        if name!="restore":
            c.add_argument("--index",nargs=2,metavar=("INDEX","DIGEST"))
        if name=="inspect":
            c.add_argument("--save",type=Path)
        elif name=="query":
            for key in ("group","session","source"):
                c.add_argument(key)
            for key in ("start","end","at"):
                c.add_argument(key,type=int)
        else:
            c.add_argument("original",type=Path)
            c.add_argument("dest",type=Path)
    a=cli.parse_args()
    if a.op=="gui":
        from tools.environment_browser import launch
        return launch()
    prior=load(Path(a.index[0]),a.index[1],a.pin) if getattr(a,"index",None) else None
    if a.op=="inspect":
        result=inspect(a.store,a.pin,a.save,prior)
    elif a.op=="restore":
        result=restore(a.store,a.pin,a.original,a.dest)
    else:
        result=query(a.store,a.pin,a.group,a.session,a.source,a.start,a.end,a.at,prior)
    sys.stdout.buffer.write(pack(result))
    return int(result.get("state") in ("gap","damaged","truncated"))


if __name__=="__main__":
    try:
        sys.exit(main())
    except ERRORS as exc:
        sys.exit("unknown / refused: "+str(exc))
