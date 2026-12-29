"""Run isolated producer and recipient processes on synthetic fixtures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter

if not __debug__:
    raise SystemExit("Assertions required")
p=argparse.ArgumentParser()
p.add_argument("folder",type=Path)
p.add_argument("--tk",action="store_true")
p.add_argument("--python-only",action="store_true")
p.add_argument("--foreign",nargs="*",type=Path,default=[])
a=p.parse_args()
root=a.folder.resolve()
root.mkdir()
src=Path(__file__).resolve().parent
py=[sys.executable,"-I","-B","-S","-X","utf8"]
producer=py+[src/"tabletop.py"]
consumer=root/"receiver"
consumer.mkdir()
tools=consumer/"tools"
tools.mkdir()
(tools/"__init__.py").write_bytes(b"")
for file in ("tabletop.py","tabletop_gui.py","desk_dataset.py","desk_workbench.py",
             "desk_clock.py","desk.py","desk_view.py","indoor_save.py",
             "tabletop.mjs","desk_dataset.mjs","desk_projection.mjs"):
    shutil.copyfile(src/file,tools/file)
client=py+[tools/"tabletop.py","receive"]
node=["node",tools/"tabletop.mjs"]
sha=lambda b:sha256(b).hexdigest()
pack=lambda o:(json.dumps(o,sort_keys=True,separators=(",",":"))+"\n").encode()
snapshot=lambda d:{x.relative_to(d):sha(x.read_bytes()) for x in d.rglob("*") if x.is_file()}
times=[]


def call(cmd,fail=False):
    t=perf_counter()
    r=subprocess.run(cmd,cwd=consumer,capture_output=True,timeout=25)
    if fail:
        assert r.returncode and b"unknown / refused" in r.stderr and b"Traceback" not in r.stderr,r.stderr[:200]
    else:
        assert not r.returncode,r.stderr[:300]
    if not fail and cmd[:len(client)]==client:
        times.append(round((perf_counter()-t)*1000,1))
    return r.stdout


lab=root/"producer"
pins=call([*producer,"demo",lab]).decode().split()
source,one,two=pins
assert pins==["4f50fcd79d9df6b8a47528f3317918974f800d2db73c3ff3ee2cbf2fba81dea4",
              "85b37732f208413a55a6ccff72830941de6ac39e43667052eaf34ce88f50f6e6",
              "1a675bbc7985a233f9f6add78cb69c7cecff7c54644e7865acd7fbed0d70cd48"]
initial=snapshot(lab)
for name in ("first","next"):
    shutil.copytree(lab/name,consumer/name)
assert not (consumer/"origin").exists()
first=consumer/"first/ticket.json"
later=consumer/"next/ticket.json"
d1=first.with_name("causal.json")
d2=later.with_name("causal.json")
old=[first,one]
flag="--authorized"
out=consumer/"receipt.json"
refused=0


def both(args,previous=(),auth=True,fail=True):
    global refused
    authargs=[flag] if auth else []
    opt=["--previous",previous[0],"--previous-pin",previous[1]] if previous else []
    b=call([*client,*args,*authargs,*opt],fail)
    if not a.python_only:
        other=call([*node,*args,*authargs,*previous],fail)
        if not fail:
            assert b==other
    refused+=int(fail)
    return b


prior=[first,d1,source,one]
now=[later,d2,source,two]
early=both(prior,fail=False)
current=both(now,old,fail=False)
assert json.loads(early)["records"]==12 and json.loads(current)["records"]==13
assert all(s["frames"][:3]==before["frames"] for s,before in
           zip(json.loads(current)["sessions"],json.loads(early)["sessions"]))
opts=[*client,*now,flag,"--previous",first,"--previous-pin",one]
call([*opts,"--save",out])
call([*opts,"--verify",out])
call([*opts,"--save",out],True)
assert out.read_bytes()==current
both(now,old,False)
both(prior,old)
both(now)
both(now,[first,two])
both([later,d1,source,two],old)
both([later,d2,"0"*64,two],old)
both([first,d1,source,two])
both([first,out,source,one])
for name in ("group","approval","withdrawal","session","clock","backfill","scope","prior","binding","source"):
    t=json.loads(later.read_bytes())
    rule=t["approval"]["approvals"][0]
    if name=="group":rule["group"]="bench2"
    if name=="approval":rule["approved_ms"]=100
    if name=="withdrawal":rule["withdrawn_ms"]=5000
    if name=="session":rule["session"]="room1"
    if name=="clock":rule["clock_sha256"]="1"*64
    if name=="backfill":rule["withdrawn_ms"]=3000
    if name=="scope":t["approval"]["scope"]="unknown"
    if name=="prior":t["cuts"][0]["digest"]="2"*64
    if name=="binding":t["approval"]["source_sha256"]="3"*64
    if name=="source":t["sources"]["sessions"][0]["group"]="room4"
    file=root/(name+".json")
    file.write_bytes(pack(t))
    both([file,d2,source,sha(file.read_bytes())],old)
for file in a.foreign:
    path=file.resolve()
    before=sha(path.read_bytes())
    fake=json.loads(first.read_bytes())
    fake["cuts"][0]["digest"]=before
    altered=root/"foreign-ticket.json"
    altered.write_bytes(pack(fake))
    both([altered,path,source,sha(altered.read_bytes())])
    assert sha(path.read_bytes())==before

# A coherent relabel passes the old self-pinned cut but fails against independent provenance.
obj=json.loads(d1.read_bytes())
obj["sessions"][0]["group"]="otherbench"
changed=root/"relabel.json"
changed.write_bytes(pack(obj))
assert b"12" in call([*py,tools/"desk_dataset.py","verify",changed,sha(pack(obj))])
t=json.loads(first.read_bytes())
t["cuts"][0]["digest"]=sha(pack(obj))
label=root/"replacement.json"
label.write_bytes(pack(t))
both([label,changed,source,sha(pack(t))])
policy=json.loads((lab/"revision.json").read_bytes())
policy["approvals"][0]["withdrawn_ms"]=2999
file=root/"revoked.json"
file.write_bytes(pack(policy))
call([*producer,"issue",lab/"origin",source,file,sha(pack(policy)),"5000",root/"unexpected",
      "--prior",first,"--prior-pin",one,flag],True)
assert not (root/"unexpected").exists()
assert snapshot(lab)==initial
print("12 then 13 records, prior unchanged, refused per reader",refused,"foreign count",len(a.foreign))
print("CLI process wall ms incl startup",times,"data bytes",[x.stat().st_size for x in (first,d1,later,d2,out)])
print("Receipt",sha(current))
if not a.tk:
    sys.exit(0)
sys.path.insert(0,str(consumer))
from tools.tabletop_gui import Receiver,tk
from unittest.mock import patch
errors=[]


def start():
    w=tk.Tk()
    w.report_callback_exception=lambda *args:errors.append(args)
    ui=Receiver(w)
    for v,x in zip(ui.inputs,[*now,*old]):
        v.set(str(x))
    w.update()
    assert w.winfo_ismapped()
    return w,ui


def press(k):
    ui.buttons[k].invoke()
    w.update()
    assert not errors


w,ui=start()
press("read")
assert ui.current is None and "unknown" in ui.status.get()
ui.box.invoke()
press("read")
assert ui.current==current and len(ui.table.get_children())==20
assert "已撤回" in str(ui.table.item(ui.table.get_children()[3],"values"))
assert ui.table.item(ui.table.get_children()[-1],"values")[4:7]==("已批准","unknown","unknown")
with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",root/"gui.json"]):
    press("save")
    assert "取消" in ui.status.get()
    press("save")
assert (root/"gui.json").read_bytes()==current
w.destroy()
w,ui=start()
ui.box.invoke()
with patch("tkinter.filedialog.askopenfilename",return_value=root/"gui.json"):
    press("check")
assert "复验一致" in ui.status.get()
ui.inputs[2].set("0"*64)
assert not ui.current and not ui.consent.get()
ui.box.invoke()
press("read")
assert "unknown" in ui.status.get() and not ui.table.get_children()
w.destroy()
assert snapshot(lab)==initial
print("Tk isolated receiver: consent, 20 frames, withdrawal, cancel, save, reopen, wrong source passed")
