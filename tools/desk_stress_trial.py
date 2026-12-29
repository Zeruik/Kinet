"""End-to-end K44 checks with isolated CLI processes and counterfactual controls."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk_stress as s

root = Path(sys.argv[1])
cli = [sys.executable,"-I","-S","-B","-X","utf8","tools/desk_stress.py"]
subprocess.run([*cli,"demo",root],check=True)
data = s.dataset()
src = root/"source.json"
assert src.read_bytes()==s.pack(data)
runs = data["runs"]
assert runs[4]==runs[5] and s.sample("blind")[1]!=s.sample("blind_queue")[1]
assert [s.detect(r)["state"] for r in runs]==[
    "unconfirmed","unconfirmed","candidate","candidate","unknown","unknown","conflict","quiet","unknown","conflict"]
assert s.detect(runs[0])["drops"]==4
late = deepcopy(runs[8])
assert late["probe"]["at"]==60001
late["probe"]["at"]-=1
assert s.detect(late)["state"]=="candidate"
for when,why in [(3000,"ok"),(3001,"pending")]:
    control = deepcopy(runs[2])
    control["rows"][2]["proof"] = when
    assert s.project(control,"keep")[2][0][1]==why

for r in runs:
    modified = deepcopy(r)
    for e in modified["rows"]:
        if e["rx"]>=60000:
            e.update(v=999,t=1,q=0)
    if modified["probe"] and modified["probe"]["at"]>60000:
        modified["probe"]["us"]+=999999
    assert s.detect(modified)==s.detect(r)
    prefix = s.pack(s.project(r,"keep")[:60])
    for action in ("keep","hold","split"):
        assert prefix==s.pack(s.project(modified,action)[:60])
    assert all(not f for f in s.project(r,"keep")[25:30])

report = s.compare(data)
assert [(v["reasons"]["ok"],v["outside"],v["common"]) for v in report.values()]==[
    (1035,985,735),(1035,3,735),(975,123,735),(795,3,735)]
assert report["corroborated"]["alarms"]==dict(TN=4,TP=2,FN=4)
assert report["single"]["alarms"]==dict(TP=4,TN=1,FN=2,FP=3)
expected = root/"expected.json"
actions = "keep keep split split hold hold hold keep hold hold".split()
locks = []
for path,choices in [(expected,actions),(root/"keep.json",["keep"]*10),
                     (root/"hold.json",["keep" if i in (0,1,7) else "hold" for i in range(10)])]:
    subprocess.run([*cli,"save",root,path,"--actions",*choices],check=True,stdout=subprocess.DEVNULL)
    subprocess.run([*cli,"verify",root,path],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(["node","tools/desk_stress.mjs",src,path],check=True)
    locks.append([r["locked"] for r in s.decode(path.read_bytes())["reports"]])
assert locks[0]==locks[1]==locks[2]
other = root/"other.json"
raw = expected.read_bytes()
for key,value in [("schema","kinet.desk-reset-review/1"),("source_sha256","0"*64),("threshold_us",149999),
                  ("lock_ms",59999),("action","split"),("locked","a"*64),("frames",[]),("truncate",None)]:
    altered = s.decode(raw)
    if key in altered:
        altered[key]=value
    else:
        altered["reports"][4][key]=value
    other.write_bytes(raw[:-7] if key=="truncate" else s.pack(altered))
    for cmd in [[*cli,"verify",root,other],["node","tools/desk_stress.mjs",src,other]]:
        assert subprocess.run(cmd,capture_output=True).returncode!=0
for target in (src,expected):
    assert subprocess.run([*cli,"save",root,target,"--actions",*actions],capture_output=True).returncode!=0
assert src.read_bytes()==s.pack(data) and expected.read_bytes()==raw
print("Stress 10 trials, 3 receipts, identical prefixes, 8 refusals twice, original retained")
