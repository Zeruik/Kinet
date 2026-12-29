"""Bounded local imports of pinned synthetic environmental observations."""
import argparse
import json
from pathlib import Path
import re
import sys
import zlib

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.desk import UNITS, check, decode, fields, number, pack, read, sha
from tools.indoor_save import save

SIZE = 256
LIMIT = 65536
FORM = "kinet.environment-pages/1"
ERRORS = (OSError, ValueError, TypeError, KeyError, RecursionError, zlib.error)


def guard_output(path):
    # A separate CLI process may not have a source path from the import screen.
    parent=path.parent.resolve()
    check(not (parent/"archive.json").exists() and
          not ((parent/"manifest.json").exists() and (parent/"raw.jsonl").exists()),
          "choose a destination outside raw and archive folders")


def sample(folder, count, future=0):
    guard_output(folder)
    number(count, 1, SIZE*256)
    folder.mkdir()
    plan = dict(schema=FORM, group="bench-a", session="day1", clock="sim-ms",
                units=UNITS, count=count, pages=[])
    with (folder/"raw.jsonl").open("xb") as f:
        for start in range(0, count, SIZE):
            page = bytearray()
            for i in range(start, min(count, start+SIZE)):
                t = i*10
                k = i % 3
                value = [400, 21700, 650][k] + i % 13 + (future if i==count-1 else 0)
                row = dict(seq=i, source=("light","surface","mass")[k], capture=t,
                           visible=None if i%17==0 else t+(120 if i%7==0 else 10),
                           value=None if i%23==0 else value)
                page.extend(pack(row))
            plan["pages"].append(sha(page))
            f.write(page)
    data = pack(plan)
    save(folder/"manifest.json",data)
    return sha(data)


def parse(raw, pin):
    check(sha(raw)==pin, "independent manifest digest mismatch")
    p = decode(raw)
    fields(p,"schema group session clock units count pages")
    check(pack(p)==raw and p["schema"]==FORM and p["units"]==UNITS and
          p["clock"]=="sim-ms", "wrong observation profile")
    for key in ("group","session"):
        check(re.fullmatch("[a-z][a-z0-9-]{0,31}", p[key]), "bad identity")
    n = number(p["count"],1,SIZE*256)
    check(type(p["pages"]) is list and len(p["pages"])==(n+SIZE-1)//SIZE and
          all(re.fullmatch("[0-9a-f]{64}", h) for h in p["pages"]), "bad page directory")
    return p


def unpack(raw, codec):
    if codec=="plain":
        return raw
    d = zlib.decompressobj()
    payload = d.decompress(raw,LIMIT+1)
    check(d.eof and not d.unused_data and len(payload)<=LIMIT, "bad compressed page")
    return payload


def rows(page, expected, start, amount):
    check(len(page)<=LIMIT and sha(page)==expected, "page digest mismatch")
    lines = page.split(b"\n")
    check(len(lines)==amount+1 and not lines[-1], "wrong page length")
    for i,line in enumerate(lines[:-1],start):
        check(len(line)<256,"row length")
        r=decode(line)
        fields(r,"seq source capture visible value")
        check(number(r["seq"])==i and r["source"] in UNITS and pack(r)==line+b"\n",
              "wrong sequence or source")
        t=number(r["capture"])
        if r["visible"] is not None:
            number(r["visible"],t)
        if r["value"] is not None:
            number(r["value"],-100000 if r["source"]=="surface" else 0,1000000)
        yield r


def scan(store, pin, source=None, codec=None, selection=None):
    """Yield page-level progress. Closing the iterator never publishes a partial page."""
    target=store/"archive.json"
    importing=source is not None
    check(not store.is_symlink(),"archive link")
    if importing:
        guard_output(store)
        check(not store.resolve().is_relative_to(source.resolve()),
              "choose an archive outside the original folder")
        original=read(source,"manifest.json",32768)
        p=parse(original,pin)
        check(codec in ("plain","zlib"),"choose storage")
        raw=source/"raw.jsonl"
        check(not raw.is_symlink() and raw.is_file() and raw.stat().st_size<=256*p["count"],
              "raw input missing or too large")
        header=pack(dict(schema="kinet.environment-store/1",codec=codec,manifest=p))
        if not store.exists():
            store.mkdir()
        if not target.exists():
            check(not any(store.iterdir()),"choose an empty archive folder")
            save(target,header)
        check(read(store,target.name,32768)==header,"different archive or codec")
    else:
        header=decode(read(store,target.name,32768))
        fields(header,"schema codec manifest")
        codec=header["codec"]
        check(codec in ("plain","zlib") and header["schema"]=="kinet.environment-store/1",
              "wrong storage version")
        p=parse(pack(header["manifest"]),pin)
    if selection:
        group,session,at=selection
        check((p["group"],p["session"])==(group,session),"different group or session")
        number(at)
    names={f"{i:04}.page" for i in range(len(p["pages"]))}
    for path in store.iterdir():
        check(path.name in names or path==target or
              re.fullmatch(r"\.kinet-[a-z0-9_]+\.partial",path.name),"unrecognized archive entry")
    # A missing interior page is damage, not an invitation to rewrite history.
    present=sorted(n for n in names if (store/n).exists())
    check(present==sorted(names)[:len(present)],"gap in prefix")
    latest={}
    done=unknown=missing=0
    stream=raw.open("rb") if importing else None
    try:
        for i,h in enumerate(p["pages"]):
            path=store/f"{i:04}.page"
            amount=min(SIZE,p["count"]-done)
            existing=path.exists()
            if importing:
                page=b"".join(stream.readline(257) for _ in range(amount))
                if i==len(p["pages"])-1:
                    check(not stream.read(1),"unexpected tail")
                if existing:
                    check(unpack(read(store,path.name,LIMIT+128),codec)==page,"stored page differs")
            elif existing:
                page=unpack(read(store,path.name,LIMIT+128),codec)
            else:
                break
            for r in rows(page,h,done,amount):
                unknown+=r["visible"] is None
                missing+=r["value"] is None
                if selection and r["visible"] is not None and r["visible"]<=at:
                    key=r["source"]
                    if key not in latest or (r["capture"],r["seq"])>(latest[key]["capture"],latest[key]["seq"]):
                        latest[key]=r
            if importing and not existing:
                save(path,page if codec=="plain" else zlib.compress(page,1))
            done+=amount
            if done<p["count"]:
                yield dict(state="append" if not existing else "checked",rows=done,total=p["count"])
    finally:
        if stream:
            stream.close()
    if selection:
        check(done==p["count"],"incomplete archive")
        yield dict(schema="kinet.environment-asof/1",group=group,session=session,
                   clock=p["clock"],units=UNITS,at=at,latest=latest)
    else:
        yield dict(state="complete" if done==p["count"] else "partial",rows=done,
                   total=p["count"],missing=missing,unknown=unknown,codec=codec)


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("gui")
    demo=sub.add_parser("sample")
    demo.add_argument("folder",type=Path)
    demo.add_argument("count",type=int)
    for op in ("import","status","asof"):
        c=sub.add_parser(op)
        c.add_argument("store",type=Path)
        c.add_argument("pin")
        if op=="import":
            c.add_argument("source",type=Path)
            c.add_argument("codec",choices=("plain","zlib"))
            c.add_argument("--pause-after",type=int)
        if op=="asof":
            c.add_argument("group")
            c.add_argument("session")
            c.add_argument("at",type=int)
    a=parser.parse_args()
    if a.command=="gui":
        from tools.environment_gui import launch
        launch()
    elif a.command=="sample":
        print(sample(a.folder,a.count))
    else:
        selection=(a.group,a.session,a.at) if a.command=="asof" else None
        for event in scan(a.store,a.pin,getattr(a,"source",None),getattr(a,"codec",None),selection):
            if a.command=="import" or event.get("state") not in ("append","checked"):
                print(pack(event).decode().strip(),flush=True)
            if getattr(a,"pause_after",None)==event.get("rows",-1) and event["rows"]<event["total"]:
                print("paused",file=sys.stderr)
                return 2


if __name__=="__main__":
    try:
        sys.exit(main())
    except ERRORS as e:
        sys.exit("unknown / refused: "+str(e))
    except KeyboardInterrupt:
        sys.exit(130)
