"""Offline indoor candidate. History and independent evidence never join."""
import argparse
import importlib.resources
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import rn_history as rn, rn_delivery as rd, evidence_book as eb
from tools.indoor_save import save

VERSION="K52-rc1"
BOOK_PIN="2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454"
SLOT_PIN="3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46"
SLOT_ID="abcdef0123456789"*2


def history(path,pin,session="",reader=""):
    archive=Path(path)
    raw=rn.read(archive)
    h=rn.decode(raw,rn.FILE,rn.BODY)
    if session or reader:
        rn.require(reader in rd.SLOTS,"reader")
        folder=archive.parent/reader
        rn.require(not folder.is_symlink(),"slot path")
        journal=rd.inspect(raw,rn.read(folder/"events",16384),rn.read(folder/"marks",504),
                           session,reader,pin)
    else:
        rn.require(pin==rn.FILE,"archive pin")
        journal=None
    return dict(schema="kinet.indoor-history/1",profile="RDJ1" if journal else "RN1",
                archive=h,journal=journal,authorization="not_inferred",causal_features=0)


def demo(out):
    if __package__ and not Path(__file__).is_file():
        data=importlib.resources.files("tools").joinpath("ordinary.jsonl").read_bytes()
    else:
        data=(Path(__file__).resolve().parents[1]/"examples/indoor/ordinary.jsonl").read_text("ascii").encode()
    marks=b""
    end=0
    for frame in data.splitlines(keepends=True):
        end+=len(frame)
        marks+=end.to_bytes(4,"big")+bytes.fromhex(rn.digest(frame))
    raw=rn.sample()
    rd.inspect(raw,data,marks,SLOT_ID,"ordinary",SLOT_PIN)
    book=eb.pack(eb.sample())
    rn.require(eb.sha(book)==BOOK_PIN,"example changed")
    out.mkdir()
    (out/"history").mkdir()
    (out/"history/ordinary").mkdir()
    (out/"independent").mkdir()
    for name,b in [("history/archive.rn1",raw),("history/ordinary/events",data),
                   ("history/ordinary/marks",marks),("independent/book.json",book)]:
        save(out/name,b)
    print("RN1",rn.FILE,"\nRDJ1",SLOT_PIN,SLOT_ID,"ordinary","\nIndependent",BOOK_PIN,eb.SESSION,"desk-a")


def main():
    if sys.argv[1:2]==["book"]:
        del sys.argv[1]
        eb.main()
        return
    p=argparse.ArgumentParser(description="Kinet indoor synthetic workbench. Use book --help for locks.")
    p.add_argument("--version",action="version",version=VERSION)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("gui")
    sub.add_parser("demo").add_argument("out",type=Path)
    for name in ("history","reopen"):
        c=sub.add_parser(name)
        c.add_argument("archive")
        c.add_argument("pin")
        c.add_argument("report",type=Path)
        c.add_argument("--slot",nargs=2,metavar=("SESSION","READER"))
        c.add_argument("--history-only",required=True,action="store_true")
    a=p.parse_args()
    if a.command=="gui":
        from tools.indoor_gui import launch
        launch()
    elif a.command=="demo":
        demo(a.out)
    else:
        result=history(a.archive,a.pin,*(a.slot or []))
        data=eb.pack(result)
        if a.command=="history":
            save(a.report,data)
        else:
            eb.need(eb.read(a.report)==data,"history mismatch")
        print(result["profile"],"recorded 9, causal features 0, authorization not inferred")
        if result["journal"]:
            for x in result["journal"]["rows"]:
                print(x["seq"],x["delivery"],x["processing"])


def entry():
    try:
        main()
    except (OSError,ValueError) as exc:
        raise SystemExit("Refused: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))


if __name__=="__main__":
    entry()
