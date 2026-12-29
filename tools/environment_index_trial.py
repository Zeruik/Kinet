"""Data-only CLI and optional Tk tests, including unselected page damage."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zlib

if not __debug__:
    sys.exit("assertions required")
parser=argparse.ArgumentParser()
parser.add_argument("folder",type=Path)
parser.add_argument("--tk",action="store_true")
parser.add_argument("--foreign",nargs="*",type=Path,default=[])
a=parser.parse_args()
root=a.folder.resolve()
root.mkdir()
base=Path(__file__).resolve().parent
py=[sys.executable,"-I","-S","-B","-X","utf8"]
cli=py+[base/"environment_index.py"]
old=py+[base/"environment_pages.py"]
sha=lambda b:hashlib.sha256(b).hexdigest()
snap=lambda d:{p.name:sha(p.read_bytes()) for p in d.iterdir()}
count=0


def run(*args,rc=0):
    global count
    r=subprocess.run([*cli,*map(str,args)],capture_output=True,timeout=30)
    assert r.returncode==rc,(args,r.stderr[:150],r.stdout[:140])
    if rc:
        count+=1
        if not r.stdout:
            assert b"unknown / refused" in r.stderr
            return None
    return json.loads(r.stdout)


def independent(folder):
    body=[]
    for p in sorted(folder.glob("*.page")):
        b=p.read_bytes()
        if codec=="zlib":
            b=zlib.decompress(b)
        assert sha(b)==plan["pages"][len(body)]
        body.append(b)
    assert b"".join(body)==raw


source=root/"raw"
pin=subprocess.check_output([*old,"sample",source,"4099"]).decode().strip()
raw=(source/"raw.jsonl").read_bytes()
plan=json.loads((source/"manifest.json").read_bytes())
assert snap(source)["manifest.json"]==pin
before=snap(source)
data=list(map(json.loads,raw.splitlines()))
scope=["bench-a","day1","mass",2400,2700,2700]
for codec in ("zlib","plain"):
    store=root/codec
    cmd=[*old,"import",store,pin,source,codec]
    pause=subprocess.run([*cmd,"--pause-after","512"],capture_output=True)
    assert pause.returncode==2
    partial=root/(codec+".prefix")
    ck=run("inspect",store,pin,"--save",partial)
    assert ck["verified"]==512 and ck["state"]=="partial"
    checkpoint=["--index",partial,ck["checkpoint"]]
    subprocess.check_output(cmd)
    original=snap(store)
    idx=root/(codec+".index")
    complete=run("inspect",store,pin,*checkpoint,"--save",idx)
    assert complete["state"]=="complete" and complete["verified"]==4099
    key=complete["checkpoint"]
    assert key==sha(idx.read_bytes())
    fast=["--index",idx,key]
    again=root/(codec+".rebuild")
    assert run("inspect",store,pin,"--save",again)["checkpoint"]==key
    assert idx.read_bytes()==again.read_bytes()
    independent(store)
    run("inspect",store,pin,"--save",idx,rc=1)
    run("inspect",store,pin,"--save",store/"other",rc=1)
    run("query",store,pin,*scope,*checkpoint,rc=1)
    run("query",store,pin,*scope,"--index",idx,"0"*64,rc=1)
    for k in range(3):
        bad=scope.copy()
        bad[k]="other"
        run("query",store,pin,*bad,*fast,rc=1)
    for channel in plan["units"]:
        for low,high,at in ((2400,2700,2700),(2400,2700,2900),(0,0,0),(40960,40980,42000)):
            q=["query",store,pin,"bench-a","day1",channel,low,high,at]
            full=run(*q)
            part=run(*q,*fast)
            expected=[r for r in data if r["source"]==channel and low<=r["capture"]<=high
                      and r["visible"] is not None and r["visible"]<=at and r["value"] is not None]
            assert full["data"]==part["data"] and part["data"]["items"]==expected
            assert len(part["checked"])<=2 and len(full["checked"])==17
            assert part["integrity"]=="unchecked pages unknown"
    run("query",store,pin,"bench-a","day1","light",0,40980,42000,*fast,rc=1)
    print(codec,key,flush=True)
    assert snap(store)==original

for name in ("missing","damage","cut","other","meta","debris","gap"):
    target=root/name
    target.mkdir()
    for p in store.iterdir():
        b=p.read_bytes()
        if p.name=="0016.page" and name=="missing" or p.name=="0001.page" and name=="gap":
            continue
        if p.name=="0001.page" and name=="cut":
            b=b[:-1]
        if (p.name=="0000.page" and name=="damage") or (p.name=="0010.page" and name=="other"):
            b=b"x"+b[1:]
        if name=="meta" and p.name=="archive.json":
            b=b.replace(b"day1",b"day2")
        (target/p.name).write_bytes(b)
    if name=="debris":
        (target/".kinet-unfinished.partial").write_bytes(b"torn")
    first=snap(target)
    if name=="debris":
        status=run("inspect",target,pin,*fast)
        assert status["temporary_files"]==1 and status["verified"]==4099
    elif name=="meta":
        run("inspect",target,pin,*fast,rc=1)
        run("query",target,pin,*scope,*fast,rc=1)
    else:
        status=run("inspect",target,pin,*fast,rc=1)
        assert status["state"]==("damaged" if name in ("damage","other") else "truncated")
        if name=="missing":
            assert run("inspect",target,pin)["state"]=="partial"
        if name=="gap":
            assert run("inspect",target,pin,rc=1)["state"]=="gap"
        if name=="other":
            assert run("query",target,pin,*scope,*fast)["integrity"]=="unchecked pages unknown"
            run("query",target,pin,*scope,rc=1)
        else:
            run("query",target,pin,*scope,*fast,rc=1)
    assert first==snap(target)

broken=root/"cut"
saved=snap(broken)
copy=root/"recovered"
run("restore",broken,pin,source,broken/"inside",rc=1)
assert run("restore",broken,pin,source,copy)["state"]=="complete"
run("restore",broken,pin,source,copy,rc=1)
assert snap(copy)==original and snap(broken)==saved
assert json.loads(subprocess.check_output([*old,"status",copy,pin]))["state"]=="complete"
for i,f in enumerate(a.foreign):
    bad=root/("foreign"+str(i))
    bad.mkdir()
    value=f.read_bytes()
    (bad/"archive.json").write_bytes(value)
    run("inspect",bad,sha(value),rc=1)
    assert value==f.read_bytes()
assert snap(source)==before and snap(store)==original
print("refused",count,"legacy",len(a.foreign),"source",pin,flush=True)

if not a.tk:
    sys.exit()
sys.path.insert(0,str(base.parent))
from tools.environment_browser import Browser,tk
from unittest.mock import patch
w=tk.Tk()
ui=Browser(w)
w.update()
assert w.winfo_ismapped()
for k,v in zip(ui.values,[store,pin,"","",*scope]):
    ui.values[k].set(str(v))


def click(op):
    ui.buttons[op].invoke()
    end=time.monotonic()+15
    while ui.task and time.monotonic()<end:
        w.update()
        time.sleep(0.01)
    assert ui.task is None,ui.message.get()


with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",str(root/"gui.index")]):
    click("save")
    assert "取消" in ui.message.get()
    click("save")
assert ui.values["digest"].get()==key
click("bounded")
assert "2/17" in ui.message.get() and ui.table.get_children()
ui.values["store"].set(str(root/"other"))
click("bounded")
assert "unknown" in ui.message.get()
click("inspect")
assert "damaged" in ui.message.get() and not ui.table.get_children()
ui.values["store"].set(str(broken))
click("inspect")
assert "truncated" in ui.message.get()
with patch("tkinter.filedialog.askdirectory",return_value=str(source)), patch(
        "tkinter.filedialog.asksaveasfilename",return_value=str(root/"gui.recovered")):
    click("restore")
assert snap(root/"gui.recovered")==original and snap(broken)==saved
ui.close()
print("Windows Tk mapped, cancel, rebuild, scope, corruption, restore passed")
