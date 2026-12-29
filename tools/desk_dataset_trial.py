"""Synthetic-only integration test. No model training, device or external runtime."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys

if not __debug__:
    raise SystemExit("Assertions required")
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from tools import desk_dataset as ds, desk_dataset_sample as example
from tools.desk import pack,sha
out=Path(sys.argv[1]).resolve()
out.mkdir()
cli=[sys.executable,"-I","-S","-B","-X","utf8",base/"desk_dataset.py"]
node=["node",base/"desk_dataset.mjs"]


def call(args,fail=False):
    p=subprocess.run(args,capture_output=True,timeout=20,cwd=out)
    if fail:
        assert p.returncode and b"Refused:" in p.stderr and b"Traceback" not in p.stderr,p.stderr[:220]
    else:
        assert p.returncode==0,p.stderr[:220]
    return p.stdout.decode()


def hashes(p):
    return {x.relative_to(p):sha(x.read_bytes()) for x in p.rglob("*") if x.is_file()}


def both(path,reject=False,pin=None):
    h=pin or sha(path.read_bytes())
    a=call([*cli,"verify",path,h],reject)
    b=call([*node,path,h],reject)
    if not reject:
        assert int(a.split()[-1])==json.loads(b)["count"]


variants={}
for label,when,future in [("late",3001,0),("on",3000,0),("unknown",None,0),("changed",3001,73)]:
    root=out/label
    root.mkdir()
    raw=root/"sources"
    pin=call([*cli,"demo",raw]).strip() if label=="late" else example.demo(raw,when,future)
    original=hashes(raw)
    for kind,filename in [("causal","cut.json"),("history","retrospective.json")]:
        call([*cli,kind,raw,pin,"3000",root/filename])
    result=(root/"cut.json").read_bytes()
    review=(root/"retrospective.json").read_bytes()
    assert json.loads(review)["causal_sha256"]==sha(result)
    both(root/"cut.json")
    both(root/"retrospective.json",True)
    assert hashes(raw)==original
    variants[label]=(result,review)
    cut=json.loads(result)
    counts=[[len(f["items"]) for f in s["frames"]] for s in cut["sessions"]]
    print(label,counts,sha(result)[:16],sha(review)[:16])
    assert counts[1][-1]==0 and counts[3]==[0,0,0]
    assert all((any(x["row"]["source"]=="mass" for x in cut["sessions"][i]["frames"][2]["items"]))==
               (when==3000) for i in [0,2])

late,audit=variants["late"]
for k in ("changed","unknown"):
    assert variants[k][0]==late and variants[k][1]!=audit
assert variants["on"][0]!=late
root=out/"late"
raw=root/"sources"
pin=sha((raw/"sources.json").read_bytes())
before=hashes(raw)
cut=json.loads(late)
call([*cli,"causal",raw,pin,"3000",root/"cut.json"],True)
assert (root/"cut.json").read_bytes()==late
full=out/"full.json"
future=out/"future.json"
call([*cli,"causal",raw,pin,"5000",full])
changed=out/"changed/sources"
call([*cli,"causal",changed,sha((changed/"sources.json").read_bytes()),"5000",future])
assert full.read_bytes()!=future.read_bytes()
both(full)
both(future)
assert all(not s["frames"][-1]["items"] for s in json.loads(full.read_bytes())["sessions"])
old=ds.wb.load(raw/"room0",json.loads((raw/"sources.json").read_bytes())["sessions"][0]["clock_sha256"])
legacy=ds.wb.export(old,ds.wb.verify(old,raw/"room0/ledger.json"))
ds.desk.write(out/"legacy",legacy)
for path in (out/"legacy/retrospective.json",out/"legacy/features.jsonl",raw/"room0/ledger.json",raw/"sources.json"):
    both(path,True)
for path in sys.argv[2:]:
    if path!="--tk":
        both(Path(path).resolve(),True)
both(root/"cut.json",True,"f"*64)
errors=0


def reject(obj):
    global errors
    target=out/f"invalid-{errors}.json"
    target.write_bytes(pack(obj))
    both(target,True)
    errors+=1


for name in ["group","session","withdrawn","unknown","retrospective","unit","digest","late_anchor",
             "value","future","interval","duplicate","profile","scope","clock","proof","no_holdout",
             "future_status","same_record","skipped_frame","contradiction","omission"]:
    c=deepcopy(cut)
    a,b,h,u=c["sessions"]
    frame=a["frames"][2]
    x=frame["items"][0]
    if name=="group":b["split"]="holdout"
    if name=="session":b["session"]=a["session"]
    if name=="withdrawn":b["frames"][2]["items"]=frame["items"]
    if name=="unknown":u["frames"][0]["status"]="active"
    if name=="retrospective":x["history"]=json.loads(audit)
    if name=="unit":x["row"]["unit"]="g"
    if name=="digest":x["proof"]["row_sha256"]="f"*64
    if name=="late_anchor":
        mass=next(v for v in json.loads(variants["on"][0])["sessions"][0]["frames"][2]["items"]
                  if v["row"]["source"]=="mass")
        mass["anchors"][0]["confirmed_ms"]=3001
        frame["items"].append(mass)
    if name=="value":x["row"]["value"]+=1
    if name=="future":x["proof"]["confirmed_ms"]=3001
    if name=="interval":x["capture_us"][0]+=1
    if name=="duplicate":frame["items"].append(x)
    if name=="profile":c["policy"]="future"
    if name=="scope":x["anchors"][0]["epoch"]=1
    if name=="clock":x["tick_unit"]="s"
    if name=="proof":x["proof"]["confirmed_ms"]=None
    if name=="no_holdout":h["split"]=u["split"]="development"
    if name=="future_status":a["withdrawn_ms"]=3001
    if name=="same_record":h["frames"][2]["items"]=frame["items"]
    if name=="contradiction":x["anchors"][0]["confirmed_ms"]=2
    if name=="omission":
        x["anchors"].pop(0)
        x["capture_us"]=ds.clock.bounds(dict(x["row"],step_ms=1),x["anchors"],x["ppm"])
    if name=="skipped_frame":a["frames"].pop()
    reject(c)
assert before==hashes(raw)
print("Independent refusals per reader",errors,"plus old profiles, both retrospective types and wrong pin")
if "--tk" not in sys.argv:
    sys.exit(0)
from tools.desk_dataset_gui import Panel,tk
from unittest.mock import patch
errors=[]
w=tk.Tk()
w.report_callback_exception=lambda *args:errors.append(args)
panel=Panel(w)
w.update()
assert w.winfo_ismapped()


def press(op):
    panel.actions[op].invoke()
    w.update()
    assert not errors


for field,value in zip(panel.inputs,[raw,pin,"3000"]):
    field.set(str(value))
press("preview")
assert len(panel.table.get_children())==12
with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",out/"gui-cut",out/"gui-history"]):
    press("causal")
    assert "取消" in panel.status.get()
    press("causal")
    press("history")
assert (out/"gui-cut").read_bytes()==late and (out/"gui-history").read_bytes()==audit
for name,ok in [("gui-history",False),("gui-cut",True)]:
    panel.inputs[0].set(str(out/name))
    panel.inputs[1].set(sha((out/name).read_bytes()))
    press("verify")
    assert ("验收通过" in panel.status.get())==ok
    assert bool(panel.table.get_children())==ok
    assert panel.actions["causal"].instate(["disabled"])
w.destroy()
assert hashes(raw)==before
print("Tk mapped widgets: 12 frames, cancel, both exact exports, reject retrospective and accept causal passed")
