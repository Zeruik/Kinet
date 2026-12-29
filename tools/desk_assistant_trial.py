"""Build a standalone source preview and exercise it outside the source tree."""
from pathlib import Path
from copy import deepcopy
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk_assistant as app

out = Path(sys.argv[1]).resolve()
out.mkdir()
bundle = out/"assistant-preview.zip"
files = ["LICENSE","NOTICE","docs/DESK-ASSISTANT.md"]+["tools/"+f for f in (
    "desk.py","desk_view.py","desk_stress.py","desk_stress.mjs","desk_stress_view.py",
    "desk_signal.mjs","desk_assistant.py","desk_assistant.mjs","desk_assistant_view.py")]
with ZipFile(bundle,"x") as z:
    for f in files:
        info = ZipInfo(f)
        # Use one ZIP attribute convention on every builder.
        info.create_system = 3
        info.external_attr = 0o600 << 16
        z.writestr(info,Path(f).read_bytes())
install = out/"Desk Preview"
with ZipFile(bundle) as z:
    assert all(i.create_system==3 and i.external_attr==0o600 << 16 for i in z.infolist())
    assert z.namelist()==files and z.testzip() is None
    for f in files:
        dest = install/f
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(z.read(f))
        assert dest.read_bytes()==Path(f).read_bytes()
print("Assistant preview",app.sha(bundle.read_bytes()))
cli = [sys.executable,"-I","-B","-S","-X","utf8",install/"tools/desk_assistant.py"]
review = out/"review"
src = review/"source.json"
expected = review/"expected.json"
peer = ["node",install/"tools/desk_assistant.mjs",src]
def run(args,fail=False):
    p = subprocess.run(args,cwd=out,capture_output=True,timeout=30)
    assert bool(p.returncode)==fail and b"Traceback" not in p.stderr,p.stderr[:300]
    return p.stdout


assert run([*cli,"demo",review]).count(b"manual")==6
data, truth = app.fixture()
assert src.read_bytes()==app.pack(data)
choices = "keep/queue split/anchor hold/missing split/anchor hold/missing keep/queue".split()
manual = review/"manual.json"
for dest,flag in [(manual,[]),(expected,["--assist"])]:
    run([*cli,"save",review,dest,*flag,"--choices",*choices])
    run([*cli,"verify",review,dest])
    run([*peer,dest])
a,b = [app.decode(p.read_bytes())["reports"] for p in (manual,expected)]
assert all(x["hint"] is None and x["frames"]==y["frames"] for x,y in zip(a,b))
assert [x["hint"]["state"] for x in b]==["unconfirmed","candidate","unknown","conflict","unknown","candidate"]
alt = app.review(data,["keep/continuity"]*6)
assert [x["locked"] for x in alt["reports"]]==[x["locked"] for x in b]
changed = deepcopy(data)
for r in changed["runs"]:
    for row in r["rows"]:
        if row["rx"]>=60000:
            row.update(t=1,q=0,v=999)
    if r["probe"] and r["probe"]["at"]>60000:
        r["probe"]["us"]+=123456
for x,y in zip(b,app.review(changed,choices,True)["reports"]):
    assert x["locked"]==y["locked"] and x["hint"]==y["hint"]

def score(reports):
    n=bad=total=0
    for r,actual in zip(reports,truth):
        for frame in r["frames"]:
            for e in frame:
                total+=1
                if e[1]=="ok":
                    n+=1
                    bad+=int(not e[2]<=actual[e[0]]<=e[3])
    return n,total,bad


wrong = app.review(data,choices[:-1]+["split/anchor"])
print("Assistant accepted/total/outside",score(a),"faulty probe split",score(wrong["reports"]))
assert score(a)[2]<score(wrong["reports"])[2]
bad = review/"other.json"
for key,v in [("schema","kinet.desk-stress/1"),("assisted",False),("policy","other"),
              ("lock_ms",59999),("source_sha256","0"*64),("choice","split/anchor"),("frames",[])]:
    altered = app.decode(expected.read_bytes())
    if key in altered:
        altered[key]=v
    else:
        altered["reports"][2][key]=v
    bad.write_bytes(app.pack(altered))
    run([*cli,"verify",review,bad],True)
    run([*peer,bad],True)
run([*cli,"save",review,src,"--choices",*choices],True)
run([*cli,"save",review,out/"invalid.json","--choices",*(choices[:2]+["split/anchor"]+choices[3:])],True)
assert not (out/"invalid.json").exists() and src.read_bytes()==app.pack(data)
wrongdir = out/"other"
wrongdir.mkdir()
(wrongdir/"source.json").write_bytes(app.pack(changed))
run([*cli,"verify",wrongdir,expected],True)
run([*peer[:2],wrongdir/"source.json",expected],True)
print("Assistant manual/assisted identical frames, 6 frozen prefixes, 7 receipt refusals + wrong source, original retained")
