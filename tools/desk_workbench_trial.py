"""Build and test the exact offline source candidate. No network or global installation."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import subprocess
from zipfile import ZipFile, ZipInfo

if not __debug__:
    raise SystemExit("Validation must be enabled")
out = Path(sys.argv[1]).resolve()
out.mkdir()
python = [sys.executable,"-I","-S","-B","-X","utf8"]
def digest(b):
    return sha256(b).hexdigest()


def pack(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"))+"\n").encode()


def call(cmd,fail=False):
    child = subprocess.run(cmd,capture_output=True,cwd=out,timeout=40)
    assert bool(child.returncode)==fail and b"Traceback" not in child.stderr,child.stderr[:300]
    return child.stdout.decode().strip()


def bundle():
    names = ["LICENSE","NOTICE","docs/DESK-WORKBENCH.md"]+["tools/"+s for s in (
        "desk.py","desk_view.py","desk_clock.py","desk_clock_view.py","desk_projection.mjs",
        "desk_workbench.py","desk_workbench.mjs","desk_workbench_view.py")]
    files = {n:Path(n).read_bytes() for n in names}
    files["inventory.json"] = pack(dict(schema="kinet.desk-inventory/1",version="K46-preview",
        author="TechABJ",contact="zeruik@qq.com",license="LicenseRef-Kinet-See-LICENSE",
        dependencies=[],external=["Python >=3.11 stdlib","local Web Crypto browser","optional Node >=22"],
        files={n:digest(b) for n,b in files.items()}))
    files["SHA256SUMS"] = "".join(digest(b)+"  "+n+"\n" for n,b in files.items()).encode()
    dest = out/"Kinet-Desk-K46.zip"
    with ZipFile(dest,"x") as z:
        for n,b in files.items():
            info=ZipInfo(n)
            info.create_system=3
            info.external_attr=0o600<<16
            z.writestr(info,b)
    install=out/"Desk K46"
    with ZipFile(dest) as z:
        assert z.namelist()==list(files) and z.testzip() is None
        for n,b in files.items():
            target=install/n
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:
                f.write(z.read(n))
            assert target.read_bytes()==b
    print("Workbench package",digest(dest.read_bytes()))
    return install/"tools"


installed = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
if installed:
    tools = out/"view"
    cli = ([installed] if installed.suffix==".exe" else [*python,installed])+["desk"]
else:
    tools = bundle()
    cli = [*python,tools/"desk_workbench.py"]
source = out/"source"
view = out/"view"
pin = call([*cli,"demo",source])
before = {f:f.read_bytes() for f in source.iterdir()}
assert pin=="f978f9f20e7ef4670ac323d70f9fe88c31f7f20606a48cfc5ba2cdf23bca2b9e"
norm = call([*cli,"import",source,pin,"--out",view]).split()[-1]
node = ["node",tools/"desk_workbench.mjs",view/"validated.json",norm]
anchors = {"light-0":"anchor","mass-0":"anchor","surface-0":"anchor"}
actions = [anchors,anchors,{"light-0":"anchor","mass-1":"hold","surface-0":"anchor"},
           {"light-0":"anchor","mass-1":"reset","surface-0":"anchor"},{}]
def step(i,choice,prev=None,fail=False):
    file=out/(str(i)+".json")
    args=["--receipt",prev] if prev else []
    call([*cli,"step",source,pin,*args,"--choices",pack(choice).decode(),"--out",file],fail)
    return file


prev=None
for i,c in enumerate(actions,1):
    prev=step(i,c,prev)
    call([*node,prev])
    call([*cli,"verify",source,pin,"--receipt",prev])
    if i==2:
        call([*cli,"export",source,pin,"--receipt",prev,"--out",out/"partial"],True)
        assert not step("late",dict(actions[2],**{"mass-1":"reset"}),prev,True).exists()
final=prev
target=out/"export"
call([*cli,"export",source,pin,"--receipt",final,"--out",target])
call([*node,final,target])
features=(target/"features.jsonl").read_bytes().splitlines()
assert [len(json.loads(b)["samples"]) for b in features]==[4,0,2,1,0]
for line in features:
    f=json.loads(line)
    for e in f["samples"]:
        assert e["capture_us"][1]<=e["received_ms"]*1000
        assert e["received_ms"]<=e["available_ms"]<=e["confirmed_ms"]<=f["decision_ms"]
        assert all(a["confirmed_ms"]<=f["decision_ms"] for a in e["anchors"])
assert b"2001" not in features[1] and b"3001" not in features[2]
report=json.loads((target/"retrospective.json").read_bytes())
assert any(r["confirmed_ms"]==2001 and r["gate"]=="pending_confirmation" for r in report["rows"])
assert any(r["gate"]=="no_anchor" for r in report["rows"])
branch=step("branch",dict(actions[3],**{"light-0":"reject"}),out/"3.json")
fork=step("fork",{},branch)
forkdir=out/"fork"
call([*cli,"export",source,pin,"--receipt",fork,"--out",forkdir])
call([*node,fork,forkdir])
alternative=(forkdir/"features.jsonl").read_bytes().splitlines()
assert alternative[:3]==features[:3] and alternative[3]!=features[3]
assert json.loads(branch.read_bytes())["steps"][-1]["parent"]==digest((out/"3.json").read_bytes())
step("1",actions[0],fail=True)
call([*cli,"export",source,pin,"--receipt",final,"--out",target],True)
bad=out/"bad.json"
for field,value in [("schema","kinet.desk-assistant/1"),("clock_sha256","0"*64),
                    ("parent",None),("feature_sha256","0"*64),("choices",{})]:
    obj=json.loads(final.read_bytes())
    (obj if field in obj else obj["steps"][2])[field]=value
    bad.write_bytes(pack(obj))
    call([*cli,"verify",source,pin,"--receipt",bad],True)
    call([*node,bad],True)

# Rebind one future measurement through proof -> plan -> clocks, never edit the original.
future=out/"future"
future.mkdir()
for f,b in before.items():
    (future/f.name).write_bytes(b)
light=future/"light.jsonl"
lines=light.read_bytes().splitlines(keepends=True)
old=lines[-1]
lines[-1]=pack(dict(json.loads(old),value=999))
light.write_bytes(b"".join(lines))
call([*cli,"import",future,pin,"--out",out/"wrong"],True)
proof=future/"proofs.jsonl"
proof.write_bytes(proof.read_bytes().replace(digest(old).encode(),digest(lines[-1]).encode()))
plan=future/"plan.json"
obj=json.loads(plan.read_bytes())
obj["proofs_sha256"]=digest(proof.read_bytes())
obj["streams"]["light"]["sha256"]=digest(light.read_bytes())
plan.write_bytes(pack(obj))
clock=future/"clocks.json"
clock.write_bytes(pack(dict(json.loads(clock.read_bytes()),plan_sha256=digest(plan.read_bytes()))))
newpin=digest(clock.read_bytes())
call([*cli,"verify",future,newpin,"--receipt",final],True)
prev=None
for i,c in enumerate(actions):
    dest=out/("future"+str(i)+".json")
    call([*cli,"step",future,newpin,*(["--receipt",prev] if prev else []),
          "--choices",pack(c).decode(),"--out",dest])
    prev=dest
call([*cli,"export",future,newpin,"--receipt",prev,"--out",out/"later"])
later=(out/"later/features.jsonl").read_bytes().splitlines()
assert later[:3]==features[:3] and later[3]!=features[3]
assert all(f.read_bytes()==b for f,b in before.items())
print("Workbench 14 records, 4/0/2/1/0 accepted, fork and future prefixes equal, 5 corrupt receipts refused twice, source preserved")

if installed:
    raise SystemExit(0)

# Reconstruct the exact previous source preview without fetching or repackaging it for release.
previous=out/"previous.zip"
with ZipFile(previous,"x") as z:
    for n in ["LICENSE","NOTICE","docs/DESK-ASSISTANT.md"]+["tools/"+s for s in (
            "desk.py","desk_view.py","desk_stress.py","desk_stress.mjs","desk_stress_view.py",
            "desk_signal.mjs","desk_assistant.py","desk_assistant.mjs","desk_assistant_view.py")]:
        info=ZipInfo(n)
        info.create_system=3
        info.external_attr=0o600<<16
        z.writestr(info,Path(n).read_bytes())
assert digest(previous.read_bytes())=="1945fd67f2f9e01a426652a2da693b094771a1674a87096e9468022b647e79f8"
with ZipFile(previous) as z:
    z.extractall(out/"Desk K45")
legacy=[*python,out/"Desk K45/tools/desk_assistant.py"]
prior=out/"prior"
saved=out/"prior.json"
call([*legacy,"demo",prior])
call([*legacy,"save",prior,saved,"--choices",*(["hold/uncertain"]*6)])
original=saved.read_bytes()
call([*legacy,"verify",prior,saved])
call([*cli,"verify",source,pin,"--receipt",saved],True)
call([*cli,"verify",source,pin,"--receipt",final])
call([*legacy,"verify",prior,final],True)
call([*legacy,"verify",prior,saved])
assert saved.read_bytes()==original
print("Workbench separate K45 and K46 entry points, cross-rejection and return to K45 passed")
