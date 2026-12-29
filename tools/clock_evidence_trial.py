"""Local-only synthetic acceptance. Use a new output directory."""
from copy import deepcopy
from fractions import Fraction
import json
from math import floor,ceil
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

if not __debug__:
    raise SystemExit("Assertions required")
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tools import clock_evidence as ce

folder=Path(sys.argv[1]).resolve()
folder.mkdir()
cmd=[sys.executable,"-I","-S","-B","-X","utf8",root/"tools/clock_evidence.py"]
source=folder/"indoor.json"
report=folder/"report.json"
window=folder/"window.json"


def run(*args,wrong=False):
    p=subprocess.run(cmd+list(args),capture_output=True,timeout=15)
    assert (p.returncode and b"Refused" in p.stderr) if wrong else p.returncode==0,p.stderr
    return p.stdout.decode()


pinned="29522c690b463871f7b509c00cfbbc4b946bd3836346880d0db6a42c4a1729da"
assert run("demo",source).split()[0]==pinned
original=source.read_bytes()
sample=json.loads(original)
identity=[ce.SESSION,"desk-a","6000000"]
args=[source,pinned,*identity]
flag="--accept-bounds"
print(run("review",*args,report,flag).strip())
run("verify",*args,report,flag)
run("window",*args,window,flag)
run("review",*args,report,flag,wrong=True)
reference=report.read_bytes()
assert [x["seq"] for x in json.loads(window.read_bytes())["features"]]==[1,6]


def compute(obj,t=6000000):
    raw=ce.pack(obj)
    return ce.audit(raw,ce.sha(raw),ce.SESSION,"desk-a",t)


def reasons(obj):
    return [r["reason"] for r in compute(obj)["review"]]


assert reasons(sample)==["eligible","confirmation_late","ready_uncertain","missing_ready",
                         "missing_receipt","eligible"]
# Independent rational-rate oracle at both endpoints, including nonintegral products.
m=sample["mapping"]
for ppm in [0,1,100,9999,10000]:
    for elapsed in [0,1,999999,1000000,1000001,18999999,19000000]:
        rate=Fraction(ppm,1000000)
        lo=floor(m["lower"]+elapsed*(1-rate))
        hi=ceil(m["upper"]+elapsed*(1+rate))
        candidate=deepcopy(sample)
        candidate["mapping"].update(ppm=ppm,known=2000000)
        receipt=candidate["rows"][0]["receipt"]
        receipt.update(received=1000000,processed=1000000,ready=1000000+elapsed,confirmed=hi)
        assert compute(candidate,hi)["review"][0]==dict(seq=1,reason="eligible",
            intervals={"received":[2000000,2000100],"processed":[2000000,2000100],"ready":[lo,hi]})
        assert compute(candidate,hi-1)["review"][0]["reason"]!="eligible"
assert not compute(dict(sample,mapping=None))["window"]["features"]
for update,reason in [({"known":6000001},"mapping_late"),({"end":2999999},"outside_mapping"),
                      ({"lower":0},"visibility_conflict")]:
    c=deepcopy(sample)
    c["mapping"].update(update)
    if reason=="visibility_conflict":
        c["rows"][0]["receipt"]["received"]=1000000
    assert reasons(c)[0]==reason
for key in ["received","processed","ready","confirmed"]:
    c=deepcopy(sample)
    c["rows"][0]["receipt"][key]=None
    assert reasons(c)[0]=="missing_"+key
c=deepcopy(sample)
c["rows"][0]["receipt"]["confirmed"]=4000000
assert reasons(c)[0]=="confirmation_conflict"
c=deepcopy(sample)
c["rows"][1]["value"]+=17
rec=c["rows"][1].pop("receipt")
rec["row_sha256"]=ce.sha(ce.pack(c["rows"][1]))
c["rows"][1]["receipt"]=rec
assert ce.pack(compute(c)["window"])==window.read_bytes()
assert compute(c,6000001)["window"]!=compute(sample,6000001)["window"]
for part,k,v in [("mapping","clock","sim_ns"),("mapping","epoch",2),("mapping","lower",3000000),
                 ("mapping","session","0"*32),("mapping","reader","desk-b"),("mapping","ppm",True),
                 ("receipt","row_sha256","0"*64),("receipt","session","1"*32),("receipt","reader","desk-b"),
                 ("receipt","epoch",2),("receipt","received",2000001),("receipt","ready",2**53)]:
    c=deepcopy(sample)
    (c["mapping"] if part=="mapping" else c["rows"][0]["receipt"])[k]=v
    try:
        compute(c)
    except ValueError:
        continue
    raise AssertionError(k)
for name,obj in [("unmapped",dict(sample,mapping=None)),("late",dict(sample,mapping=dict(m,known=6000001)))]:
    path=folder/(name+".json")
    path.write_bytes(ce.pack(obj))
    print(run("review",path,ce.sha(path.read_bytes()),*identity,folder/(name+"-report.json"),flag).strip())
for bad in [report,window,*map(Path,sys.argv[2:])]:
    run("review",bad,ce.sha(bad.read_bytes()),*identity,folder/"unexpected.json",flag,wrong=True)
    assert not (folder/"unexpected.json").exists()
run("review",source,pinned,ce.SESSION,"desk-b","6000000",folder/"unexpected.json",flag,wrong=True)
fake=folder/"fake.json"
fake.write_bytes(reference.replace(b"eligible",b"unknown"))
run("verify",*args,fake,flag,wrong=True)
assert source.read_bytes()==original and report.read_bytes()==reference
print("35 rational intervals with upper and upper-1, 12 binding/type errors, missing stages, future control and CLI passed")

import tkinter as tk
from tools.clock_evidence_gui import Review


def open_form():
    win=tk.Tk()
    win.report_callback_exception=lambda *a:errors.append(a)
    form=Review(win)
    win.update()
    assert win.winfo_ismapped()
    for field,value in zip(form.values,args):
        field.set(str(value))
    form.buttons["inspect"].invoke()
    win.update()
    assert len(form.table.get_children())==6 and form.buttons["save"].instate(["disabled"])
    form.accept.invoke()
    return win,form


errors=[]
w,ui=open_form()
with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",folder/"gui.json",folder/"gui-window.json",source]):
    ui.buttons["save"].invoke()
    assert "取消" in ui.status.get()
    ui.buttons["save"].invoke()
    ui.buttons["window"].invoke()
    assert (folder/"gui.json").read_bytes()==reference
    assert (folder/"gui-window.json").read_bytes()==window.read_bytes()
    ui.buttons["save"].invoke()
    assert "FileExistsError" in ui.status.get()
w.destroy()
w,ui=open_form()
with patch("tkinter.filedialog.askopenfilename",side_effect=[folder/"gui.json",fake]):
    ui.buttons["verify"].invoke()
    assert "复算一致" in ui.status.get()
    ui.buttons["verify"].invoke()
    assert "不一致" in ui.status.get() and not ui.current
ui.values[3].set("desk-b")
ui.buttons["inspect"].invoke()
assert "reader" in ui.status.get()
ui.values[3].set("desk-a")
ui.buttons["inspect"].invoke()
assert ui.current
ui.values[4].set("1")
assert not ui.current and not ui.consent.get()
w.destroy()
assert not errors and source.read_bytes()==original
print("Tk mapped widgets, cancel, save, window, no overwrite, new root, exact recheck, conflict and invalidation passed")
