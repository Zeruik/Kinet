"""Black-box synthetic reader. No archive implementation imports in the CLI checks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zlib

if not __debug__:
    sys.exit("Assertions required")
parser=argparse.ArgumentParser()
parser.add_argument("folder",type=Path)
parser.add_argument("--tk",action="store_true")
parser.add_argument("--foreign",type=Path,nargs="*",default=[])
args=parser.parse_args()
root=args.folder.resolve()
root.mkdir()
base=Path(__file__).resolve().parent
cli=[sys.executable,"-I","-S","-B","-X","utf8",base/"environment_pages.py"]
sha=lambda b:sha256(b).hexdigest()
pack=lambda x:(json.dumps(x,sort_keys=True,separators=(",",":"))+"\n").encode()
snap=lambda d:{p.name:sha(p.read_bytes()) for p in d.iterdir()}
refused=0


def run(*argv,rc=0):
    global refused
    cmd=subprocess.run([*cli,*map(str,argv)],cwd=root,capture_output=True,timeout=35)
    assert cmd.returncode==rc,(argv,cmd.stderr[:250])
    if rc==1:
        assert b"unknown / refused" in cmd.stderr
        refused+=1
    return cmd.stdout


src=root/"source"
pin=run("sample",src,2051).decode().strip()
original=snap(src)
raw=(src/"raw.jsonl").read_bytes()
plan=json.loads((src/"manifest.json").read_bytes())
assert original["manifest.json"]==pin
data=list(map(json.loads,raw.splitlines()))


def independently_read(store):
    meta=json.loads((store/"archive.json").read_bytes())
    assert sha(pack(meta["manifest"]))==pin
    body=[]
    for i,digest in enumerate(plan["pages"]):
        b=(store/f"{i:04}.page").read_bytes()
        if meta["codec"]=="zlib":
            b=zlib.decompress(b)
        assert sha(b)==digest
        body.append(b)
    assert b"".join(body)==raw


def view(store,pin,ms,rc=0):
    return run("asof",store,pin,"bench-a","day1",ms,rc=rc)


for codec in ["plain","zlib"]:
    store=root/codec
    op=["import",store,pin,src,codec]
    event=json.loads(run(*op,"--pause-after",512,rc=2).splitlines()[-1])
    assert event["rows"]==512
    assert json.loads(run("status",store,pin))["state"]=="partial"
    view(store,pin,200,1)
    initial=snap(store)
    run("import",store,pin,src,"plain" if codec=="zlib" else "zlib",rc=1)
    assert snap(store)==initial
    report=json.loads(run(*op).splitlines()[-1])
    assert report["state"]=="complete" and report["rows"]==2051
    assert report["missing"]==sum(r["value"] is None for r in data)
    assert report["unknown"]==sum(r["visible"] is None for r in data)
    final=snap(store)
    assert all(final[k]==v for k,v in initial.items())
    run(*op)
    assert final==snap(store)
    independently_read(store)
    for at in [0,19,20,170,240,2600,20480]:
        expected={}
        for r in data:
            if r["visible"] is not None and r["visible"]<=at:
                expected[r["source"]]=r
        assert json.loads(view(store,pin,at))["latest"]==expected
    assert json.loads(view(store,pin,240))["latest"]["mass"]["value"] is None
    for g,s in [("other","day1"),("bench-a","day2")]:
        run("asof",store,pin,g,s,300,rc=1)
    run("status",store,"0"*64,rc=1)
    for fault in ["gap","truncated"]:
        copy=root/(codec+fault)
        copy.mkdir()
        for path in store.iterdir():
            if path.name=="0001.page":
                if fault=="gap":
                    continue
                (copy/path.name).write_bytes(path.read_bytes()[:-1])
            else:
                shutil.copyfile(path,copy/path.name)
        before=snap(copy)
        run("status",copy,pin,rc=1)
        run("import",copy,pin,src,codec,rc=1)
        assert snap(copy)==before
    assert final==snap(store)
    print(codec,report,flush=True)

for kind in ("future","invalid","tail","sequence","domain","wrong"):
    alt=root/(kind+"-raw")
    alt.mkdir()
    lines=raw.splitlines(keepends=True)
    obj=json.loads(lines[-1])
    if kind=="invalid":
        obj["visible"]=0
    elif kind=="sequence":
        obj["seq"]-=1
    else:
        obj["value"]+=9
    lines[-1]=pack(obj)
    altered=dict(plan,pages=plan["pages"][:-1]+[sha(b"".join(lines[2048:]))])
    if kind=="domain":
        altered["clock"]="utc"
    b=pack(altered)
    (alt/"manifest.json").write_bytes(b)
    (alt/"raw.jsonl").write_bytes(b"".join(lines)+(b"x" if kind=="tail" else b""))
    store=root/kind
    key=pin if kind=="wrong" else sha(b)
    run("import",store,key,alt,"plain",rc=0 if kind=="future" else 1)
    if kind=="future":
        assert view(store,key,2600)==view(root/"plain",pin,2600)
        assert view(store,key,30000)!=view(root/"plain",pin,30000)
    elif store.exists():
        assert json.loads(run("status",store,key))["rows"]==2048
        view(store,key,2600,1)

for i,path in enumerate(args.foreign):
    folder=root/f"legacy{i}"
    folder.mkdir()
    b=path.read_bytes()
    (folder/"manifest.json").write_bytes(b)
    dest=root/f"bad{i}"
    run("import",dest,sha(b),folder,"plain",rc=1)
    assert not dest.exists() and path.read_bytes()==b

# Terminate only our own child after independently observing committed progress.
large=root/"long"
longpin=run("sample",large,8192).decode().strip()
store=root/"restart"
op=["import",store,longpin,large,"zlib"]
with subprocess.Popen([*cli,*op],stdout=subprocess.PIPE,cwd=root) as child:
    assert json.loads(child.stdout.readline())["rows"]==256
    child.kill()
    child.wait(timeout=10)
progress=json.loads(run("status",store,longpin))
assert 256<=progress["rows"]<8192
print("interrupted at",progress["rows"])
assert json.loads(run(*op).splitlines()[-1])["rows"]==8192
assert snap(src)==original
print("verified",refused,"refusals, old formats",len(args.foreign),"raw",original)
if not args.tk:
    sys.exit(0)

sys.path.insert(0,str(base.parent))
from tools.environment_gui import tk,Importer


def open_window():
    w=tk.Tk()
    ui=Importer(w)
    for field,value in zip(ui.vars,[src,root/"gui",pin]):
        field.set(str(value))
    w.update()
    assert w.winfo_ismapped()
    return w,ui


def finish():
    end=time.monotonic()+10
    while ui.stream and time.monotonic()<end:
        w.update()
    assert not ui.stream,ui.message.get()


w,ui=open_window()
ui.start.invoke()
assert ui.progress["value"]==256
assert json.loads(run("status",root/"gui",pin))["rows"]==256
ui.cancel.invoke()
assert "取消" in ui.message.get()
ui.close()
w,ui=open_window()
ui.status.invoke()
finish()
assert "尚未完成" in ui.message.get()
ui.vars[2].set("0"*64)
ui.start.invoke()
assert "unknown" in ui.message.get()
ui.vars[2].set(pin)
ui.start.invoke()
finish()
assert "完整" in ui.message.get() and ui.progress["value"]==2051
print("Tk",ui.message.get())
ui.close()
independently_read(root/"gui")
assert snap(src)==original
