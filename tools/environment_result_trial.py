"""Synthetic result exchange in isolated CLI processes and optional mapped Tk."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

if not __debug__:
    sys.exit("assertions required")
cli=argparse.ArgumentParser()
cli.add_argument("root",type=Path)
cli.add_argument("--tk",action="store_true")
a=cli.parse_args()
root=a.root.resolve()
root.mkdir()
base=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
pack=lambda obj:(json.dumps(obj,sort_keys=True,separators=(",",":"))+"\n").encode()
rejected=0


def call(tool,*args,fail=False):
    global rejected
    cmd=[sys.executable,"-I","-S","-B","-X","utf8",base/("environment_"+tool+".py"),*map(str,args)]
    r=subprocess.run(cmd,capture_output=True,cwd=root,timeout=25)
    if fail:
        assert r.returncode and not r.stdout and b"unknown / refused" in r.stderr,r.stderr
        rejected+=1
    else:
        assert not r.returncode,r.stderr
    return r.stdout


raw=root/"raw"
store=root/"store"
idx=root/"pages.json"
dest=root/"result.json"
pin=call("pages","sample",raw,1025).decode().strip()
call("pages","import",store,pin,raw,"plain")
key=json.loads(call("index","inspect",store,pin,"--save",idx))["checkpoint"]
snap=lambda:{p:sha(p.read_bytes()) for d in (raw,store) for p in d.iterdir()}
initial=snap()
scope=["bench-a","day1","mass",2700,3300,3300]
params=[store,pin,raw,idx,key,*scope,dest]
reply=json.loads(call("result","save",*params))
blob=dest.read_bytes()
obj=json.loads(blob)
digest=sha(blob)
assert reply["result_sha256"]==digest
assert obj["lookup_pages"]==[1] and obj["verified_pages"]==5
b=(raw/"raw.jsonl").read_bytes()
expected=[r for r in map(json.loads,b.splitlines()) if r["source"]=="mass" and
          2700<=r["capture"]<=3300 and r["value"] is not None and
          r["visible"] is not None and r["visible"]<=3300]
assert obj["selection"]["items"]==expected and obj["raw_sha256"]==sha(b)
assert obj["manifest_sha256"]==pin and obj["index_sha256"]==key
call("result","save",*params,fail=True)
call("result","save",*params[:-1],raw/"result.json",fail=True)
call("result","save",*params[:-1],store/"result.json",fail=True)
call("result","verify",*params,fail=True)


def reject(i,value,seal=digest):
    attempt=params.copy()
    attempt[i]=value
    call("result","verify",*attempt,"--expected",seal,fail=True)


for i,value in [(1,"0"*64),(4,"0"*64),(5,"bench-b"),(6,"day2"),(7,"light"),
                (8,2699),(9,3299),(10,3301)]:
    reject(i,value)
reject(-1,dest,"0"*64)
for n,changed in enumerate([blob[:-1],blob.replace(b"result/1",b"result/2"),
                            blob.replace(b"selection/1",b"selection/2"),pack(obj["selection"])]):
    file=root/f"altered{n}"
    assert changed!=blob
    file.write_bytes(changed)
    reject(-1,file,sha(changed))
for d,name,position in [(raw,"raw.jsonl",2),(store,"0004.page",0),(store,"0001.page",0)]:
    clone=root/name
    shutil.copytree(d,clone)
    f=clone/name
    # Change bytes only in isolated test copies.
    value=f.read_bytes()
    f.write_bytes(value[:-2]+b"!\n")
    reject(position,clone)

forged=json.loads(idx.read_bytes())
forged["pages"][3]["bounds"].pop("mass")
bad=root/"stale.json"
bad.write_bytes(pack(forged))
attempt=params.copy()
attempt[3:5]=[bad,sha(bad.read_bytes())]
attempt[-1]=root/"unexpected"
call("result","save",*attempt,fail=True)
assert not attempt[-1].exists()
call("result","verify",*attempt[:-1],dest,"--expected",digest,fail=True)
again=root/"rebuilt"
assert json.loads(call("index","inspect",store,pin,"--save",again))["checkpoint"]==key
params[3]=again
assert json.loads(call("result","verify",*params,"--expected",digest))["verified"]
assert dest.read_bytes()==blob and snap()==initial and sha(idx.read_bytes())==key
print("pin",pin,"index",key,"result",digest,"bytes",len(blob),"rows",len(expected),"refused",rejected,flush=True)
if not a.tk:
    sys.exit()

sys.path.insert(0,str(base.parent))
from tools.environment_browser import Browser,tk
from unittest.mock import patch


def launch():
    w=tk.Tk()
    ui=Browser(w)
    w.update()
    assert w.winfo_ismapped()
    for field,value in zip(ui.values,[store,pin,idx,key,*scope]):
        ui.values[field].set(str(value))
    combo=next(c for c in ui.widgets if c.winfo_class()=="TCombobox")
    combo.current(2)
    combo.event_generate("<<ComboboxSelected>>")
    return w,ui


def click(name):
    ui.buttons[name].invoke()
    deadline=time.monotonic()+10
    while ui.task and time.monotonic()<deadline:
        w.update()
        time.sleep(.01)
    assert not ui.task,ui.message.get()


w,ui=launch()
click("bounded")
assert "未核实页 0, 2–4" in ui.message.get() and len(ui.table.get_children())==len(expected)
print(ui.message.get())
saved=root/"from-ui.json"
with patch("tkinter.filedialog.askdirectory",return_value=str(raw)),patch(
        "tkinter.filedialog.asksaveasfilename",side_effect=["",str(saved)]):
    click("export")
    assert "取消" in ui.message.get() and not saved.exists()
    click("export")
assert ui.values["result"].get()==digest and saved.read_bytes()==blob
ui.close()
w,ui=launch()
ui.values["result"].set(digest)
with patch("tkinter.filedialog.askdirectory",side_effect=[str(raw),str(root/"raw.jsonl"),str(raw)]),patch(
        "tkinter.filedialog.askopenfilename",return_value=str(saved)):
    click("reopen")
    assert "复验通过" in ui.message.get()
    click("reopen")
    assert "unknown" in ui.message.get() and not ui.table.get_children()
    click("reopen")
    assert "复验通过" in ui.message.get()
    print(ui.message.get())
ui.values["at"].set("3400")
assert not ui.table.get_children()
ui.close()
assert snap()==initial and saved.read_bytes()==blob
