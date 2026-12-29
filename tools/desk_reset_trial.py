"""Exercise the pinned synthetic fixture through separate Python and Node processes."""
from pathlib import Path
import subprocess
import sys
from copy import deepcopy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk_reset as reset
from tools.desk import pack, sha, decode

folder = Path(sys.argv[1])
cli = [sys.executable,"-I","-S","-B","-X","utf8","tools/desk_reset.py"]
source = folder/"source.json"
pin = "b62e73ee65bea6cf29d6cdce2f61ac23377bc04494bcd1d224338343d9ea6765"
subprocess.run([*cli,"demo",folder],check=True)
assert sha(source.read_bytes())==pin
data, truth = reset.sample()
assert reset.propose(data["rows"],2260)=={}
assert set(reset.propose(data["rows"],2261))=={"mass"}
assert set(reset.propose(data["rows"],3000))=={"mass","light"}
locks = set()
for mass in ("confirm","reject"):
    for light in ("confirm","reject"):
        choice = dict(mass=mass,light=light)
        path = folder/("expected.json" if mass=="confirm" and light=="reject" else mass+light+".json")
        subprocess.run([*cli,"save",folder,path,"--mass",mass,"--light",light],check=True,
                       stdout=subprocess.DEVNULL)
        subprocess.run(["node","tools/desk_reset.mjs",source,path,pin],check=True)
        r = decode(path.read_bytes())
        locks.add(r["locked_sha256"])
        assert not r["frames"][-1]["events"]
        assert [e["reason"] for e in r["frames"][3]["events"]]==[
            "included" if light=="reject" else "no_anchor",
            "included" if mass=="confirm" else "late_arrival","included"]
        changed = deepcopy(data)
        changed["rows"][-2]["value"] = 999
        changed["rows"][-1]["tick"] = 0
        changed["rows"][-1]["seq"] = 0
        assert pack(reset.receipt(changed,choice)["frames"][:4])==pack(r["frames"][:4])
assert len(locks)==1
expected = folder/"expected.json"
subprocess.run([*cli,"verify",folder,expected],check=True)
r = decode(expected.read_bytes())
assert [e["reason"] for e in r["frames"][2]["events"]]==[
    "included","pending_review","pending_review","included"]
for when, reason in [(3001,"no_anchor"),(3000,"included")]:
    copy = deepcopy(data)
    copy["clocks"]["anchors"][-2]["confirmed_ms"] = when
    assert reset.replay(copy,"manual",{})[2]["events"][1]["reason"]==reason
metrics = reset.compare(data,truth,r["choices"])
assert [(v["reasons"]["included"],v["outside"],v["common"]) for v in metrics.values()]==[
    (12,4,11),(14,0,11),(13,2,11)]
bad = folder/"other.json"
for key,val in [("schema","kinet.desk-approval/1"),("lock_ms",2000),("source_sha256","0"*64),
                ("choices",{"mass":"auto","light":"reject"}),("frames",[])]:
    bad.write_bytes(pack({**r,key:val}))
    for cmd in [[*cli,"verify",folder,bad],["node","tools/desk_reset.mjs",source,bad,pin]]:
        assert subprocess.run(cmd,capture_output=True).returncode!=0
assert subprocess.run([*cli,"save",folder,source,"--mass","confirm","--light","reject"],
                      capture_output=True).returncode!=0
assert sha(source.read_bytes())==pin
print("Reset 4 choices, 1 frozen prefix, 3001 excluded, 3000 accepted, 5 mutations refused twice, original preserved")
