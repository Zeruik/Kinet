"""Portable read-only result. Reconcile the trusted original, store and detached index."""
import argparse
import hashlib
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.environment_index import (ERRORS, SIZE, check, directory, load, outside, pack,
                                     parse, query, read, rows, save, sha)

RESULT="kinet.environment-result/1"


def reconcile(store,pin,original,index_path,key,scope,path,expected=None,preview=None):
    if expected is None:
        outside(path,store,original)
    else:
        received=read(path.parent,path.name,160000)
        check(sha(received)==expected,"result digest mismatch")
    index=load(index_path,key,pin)
    view=query(store,pin,*scope,index)
    if preview is not None:
        check(pack(view)==preview,"preview changed, repeat indexed query")
    rebuilt,_=directory(store,pin)
    check(pack(rebuilt)==pack(index),"full archive or index mismatch, inspect and rebuild separately")
    plan=parse(read(original,"manifest.json",32768),pin)
    group,session,source,start,end,at=scope
    check((plan["group"],plan["session"])==(group,session),"source identity mismatch")
    raw=original/"raw.jsonl"
    check(raw.is_file() and not raw.is_symlink(),"original raw file required")
    digest=hashlib.sha256()
    matched=0
    with raw.open("rb") as stream:
        for i,h in enumerate(plan["pages"]):
            offset=i*SIZE
            n=min(SIZE,plan["count"]-offset)
            page=b"".join(stream.readline(257) for _ in range(n))
            digest.update(page)
            for row in rows(page,h,offset,n):
                if row["source"]!=source or not start<=row["capture"]<=end:
                    continue
                if row["value"] is None or row["visible"] is None or row["visible"]>at:
                    continue
                check(matched<len(view["data"]["items"]) and row==view["data"]["items"][matched],"selection mismatch")
                matched+=1
        check(not stream.read(1),"unexpected original tail")
    check(matched==len(view["data"]["items"]),"extra result rows")
    blob=pack(dict(schema=RESULT,manifest_sha256=pin,raw_sha256=digest.hexdigest(),
                   index_sha256=key,selection=view["data"],lookup_pages=view["checked"],
                   verified_pages=view["pages"]))
    if expected is None:
        save(path,blob)
    else:
        check(received==blob,"source, query version, scope or result differs")
    return dict(**view,result_sha256=sha(blob),verified=expected is not None)


def main():
    c=argparse.ArgumentParser(description=__doc__)
    c.add_argument("op",choices=["save","verify"])
    for k in ("store","pin","original","index","key","group","session","source","start","end","at","path"):
        c.add_argument(k,type=Path if k in ("store","original","index","path") else
                       int if k in ("start","end","at") else str)
    c.add_argument("--expected")
    a=c.parse_args()
    try:
        check((a.op=="verify")==bool(a.expected) and a.expected!="","verify requires a retained digest")
        result=reconcile(a.store,a.pin,a.original,a.index,a.key,
                         (a.group,a.session,a.source,a.start,a.end,a.at),a.path,a.expected)
        sys.stdout.buffer.write(pack(result))
    except ERRORS as e:
        sys.exit("unknown / refused: "+str(e))


if __name__=="__main__":
    main()
