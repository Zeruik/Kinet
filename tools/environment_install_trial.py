"""Exercise the installed PYZ from a clean folder without importing checkout modules."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

if not __debug__:
    sys.exit("assertions required")
p=argparse.ArgumentParser()
p.add_argument("app",type=Path)
p.add_argument("digest")
p.add_argument("folder",type=Path)
p.add_argument("--tk",action="store_true")
p.add_argument("--legacy",type=Path)
a=p.parse_args()
sha=lambda b:sha256(b).hexdigest()
assert sha(a.app.read_bytes())==a.digest
root=a.folder.resolve()
root.mkdir()
slot=root/"portable"
slot.mkdir()
app=slot/"Environment.pyz"
shutil.copyfile(a.app,app)
assert sha(app.read_bytes())==a.digest
with ZipFile(app) as z:
    assert z.testzip() is None
    sbom=json.loads(z.read("SBOM.cdx.json"))
    assert set(z.namelist())=={r["name"] for r in sbom["components"]}|{"SBOM.cdx.json"}
    for r in sbom["components"]:
        assert sha(z.read(r["name"]))==r["hashes"][0]["content"]
    assert b"TechABJ" in z.read("LICENSE") and b"unsigned" in z.read("NOTICE")
pin="5044c90560db08b7d13bb7cbf5c535079d2144d6c4d88724f6d0152a40890367"
key="c1b381d00d7ffaa8d24b2829cfbe7bb88272d4cd8af5e1e156dc99720deb9a05"
digest="8ef2a2f06c72d3dae1b9534249239168585d74bb6689aa1f8f9029aeffb96da4"
scope=["bench-a","day1","mass","2700","3300","3300"]
snap=lambda folder:{f.relative_to(folder):sha(f.read_bytes()) for f in folder.rglob("*") if f.is_file()}


def call(*args,rc=0):
    cmd=[sys.executable,"-I","-S","-B","-X","utf8",app,*map(str,args)]
    r=subprocess.run(cmd,cwd=root,capture_output=True,timeout=25)
    assert r.returncode==rc and b"Traceback" not in r.stderr,(args,r.stderr[:400])
    return r.stdout


def verify(folder):
    result=folder/"result.json"
    answer=call("verify",folder/"store",pin,folder/"raw",folder/"pages.json",key,*scope,
                result,"--expected",digest)
    assert json.loads(answer)["verified"] and sha(result.read_bytes())==digest


if a.legacy:
    folder=a.legacy.resolve()
    initial=snap(folder)
    verify(folder)
    assert initial==snap(folder)
    print("Previously saved source, archive, checkpoint and result passed read-only")
assert b"K60-dev" in call("--version")
assert call("sample","raw",1025).decode().strip()==pin
initial=snap(root/"raw")
call("import","raw/nested",pin,"raw","plain",rc=1)
assert not (root/"raw/nested").exists()
call("import","store",pin,"raw","plain","--pause-after",256,rc=2)
assert json.loads(call("inspect","store",pin))["state"]=="partial"
call("import","store",pin,"raw","plain")
call("inspect","store",pin,"--save","raw/forbidden.json",rc=1)
call("sample","store/forbidden",5,rc=1)
assert not (root/"store"/"forbidden").exists()
assert json.loads(call("inspect","store",pin,"--save","pages.json"))["checkpoint"]==key
q=json.loads(call("query","store",pin,*scope,"--index","pages.json",key))
assert q["checked"]==[1] and len(q["data"]["items"])==16
params=["store",pin,"raw","pages.json",key,*scope,"result.json"]
call("save",*params)
call("save",*params,rc=1)
verify(root)
broken=root/"changed"
shutil.copytree(root/"store",broken)
page=broken/"0003.page"
page.write_bytes(b"!"+page.read_bytes()[1:])
damage=snap(broken)
assert json.loads(call("inspect",broken,pin,rc=1))["state"]=="damaged"
call("verify",broken,*params[1:],"--expected",digest,rc=1)
assert json.loads(call("restore",broken,pin,"raw","copy"))["state"]=="complete"
assert snap(root/"copy")==snap(root/"store") and snap(broken)==damage
assert snap(root/"raw")==initial
print("Portable CLI and SBOM passed, result",digest,flush=True)
if not a.tk:
    sys.exit()

import time
import tkinter as tk
from unittest.mock import patch
sys.path.insert(0,str(app))
from tools.environment_studio import studio
assert str(app) in sys.modules["tools.environment_studio"].__file__
inputs=root/"gui-raw"
archive=root/"gui-store"
idx=root/"gui-index"
output=root/"gui-result"
errors=[]


def start():
    w=tk.Tk()
    w.report_callback_exception=lambda *e:errors.append(e)
    ui=studio(w)
    w.update()
    assert w.winfo_ismapped()
    return w,ui


def wait(done):
    until=time.monotonic()+10
    while not done() and not errors and time.monotonic()<until:
        w.update()
        time.sleep(.01)
    assert done() and not errors,errors


def click(name):
    ui.buttons[name].invoke()
    wait(lambda:ui.task is None)
    w.update()
    assert not errors,errors


w,ui=start()
click("import")
panel=ui.child
with patch("tkinter.filedialog.asksaveasfilename",return_value=str(inputs)):
    panel.sample.invoke()
assert panel.vars[2].get()==pin
panel.vars[1].set(str(archive))
panel.start.invoke()
panel.cancel.invoke()
assert panel.ready.instate(["disabled"])
panel.start.invoke()
wait(lambda:panel.stream is None)
assert panel.ready.instate(["!disabled"])
panel.ready.invoke()
assert ui.values["group"].get()=="bench-a" and ui.values["session"].get()=="day1"
with patch("tkinter.filedialog.asksaveasfilename",side_effect=[str(inputs/"bad"),str(idx)]):
    click("save")
    assert "unknown" in ui.message.get() and not (inputs/"bad").exists()
    click("save")
for k,v in zip(("source","start","end","at"),scope[2:]):
    ui.values[k].set(v)
click("bounded")
assert "未核实页 0, 2–4" in ui.message.get() and len(ui.table.get_children())==16
with patch("tkinter.filedialog.askdirectory",return_value=str(inputs)),patch(
        "tkinter.filedialog.asksaveasfilename",return_value=str(output)):
    click("export")
assert sha(output.read_bytes())==digest
ui.close()
w,ui=start()
for k,v in zip(ui.values,[archive,pin,idx,key,*scope,digest]):
    ui.values[k].set(str(v))
with patch("tkinter.filedialog.askdirectory",return_value=str(inputs)),patch(
        "tkinter.filedialog.askopenfilename",return_value=str(output)):
    click("reopen")
    assert "复验通过" in ui.message.get()
    ui.values["store"].set(str(broken))
    click("reopen")
    assert "unknown" in ui.message.get() and not ui.table.get_children()
click("inspect")
assert "damaged" in ui.message.get()
with patch("tkinter.filedialog.askdirectory",return_value=str(inputs)),patch(
        "tkinter.filedialog.asksaveasfilename",return_value=str(root/"gui-copy")):
    click("restore")
assert snap(root/"gui-copy")==snap(archive) and snap(broken)==damage
print(ui.message.get())
ui.close()
assert snap(inputs)==initial and sha(app.read_bytes())==a.digest
print("Installed Tk passed from PYZ")
