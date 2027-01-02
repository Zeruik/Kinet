"""Exercise a real historical slot and the built system candidate with isolated data."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise SystemExit("Run with checks enabled")
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("dist",type=Path)
p.add_argument("old",type=Path)
p.add_argument("out",type=Path)
p.add_argument("--previous", choices=["0.11.0", "0.12.0"], default="0.11.0")
p.add_argument("--native",action="store_true")
p.add_argument("--browser",action="store_true")
args = p.parse_args()
ROOT = Path(__file__).resolve().parents[1]
dist,old,work = [f.resolve() for f in (args.dist,args.old,args.out)]
work.mkdir()
py = [sys.executable,"-I","-S","-B","-X","utf8"]
slots = work/"升级 Kinet"
manager = dist/"lifecycle.py"
assert manager.read_bytes()==(ROOT/"tools/lifecycle.py").read_bytes()
suffix = "-windows-x64" if args.native else ""
kind = suffix or "-portable"
previous = args.previous
prior,current = previous+suffix,"0.12.1"+suffix
old_version = ("Kinet "+previous).encode()
archive=dist/("kinet-0.12.1"+kind+".zip")
pin = ("bcd0f91a4e99fd14cc154e74fdc332d3745b4281ad06771706c60a5603423745" if args.native else
       "c63a893b5849ab4a441f09341b61a78115aa4b79e32c64a86e1a1929cff0f614")


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def manage(*cmd,cancel=False,fail=False):
    proc=subprocess.run([*py,manager,"--root",slots,*cmd],cwd=work,capture_output=True,
                        input=b"n\n" if cancel else b"",timeout=150)
    if cancel:
        assert proc.returncode==130 and b"Cancelled before installation" in proc.stderr,proc.stderr[:200]
    elif fail:
        assert proc.returncode and b"Traceback" not in proc.stderr
    else:
        assert not proc.returncode,proc.stderr[:350]
    return proc.stdout.strip()


if previous == "0.12.0":
    pin = ("6f48480ac42350c6ceb183ff5db72af1dad4d0d7c451f650012b2394b760bc56" if args.native else
           "88c4d60eae68394e34f7d32c6d2f17cf027b92ca415dc471cdb76901527d0228")
base=old/("kinet-"+previous+kind+".zip")
assert digest(base)==pin
if previous == "0.12.0":
    manager=old/"lifecycle.py"
    assert digest(manager)=="e9400f7402b9350bd3c71c101b95df99421ac05081e7ba07981a7228cdac3b5f"
manage("install",base,"--sha256",pin,"--activate")
run=("run","--")
assert manage(*run,"--version")==old_version
manage(*run,"desk","--help",fail=previous == "0.11.0")
data=slots/"data"
climate=data/"climate"
manage(*run,"observations","demo",climate)
if previous == "0.12.0":
    manage(*run,"desk","studio",data/"original")
    manage(*run,"record","--out",data/"legacy.json")
    manage(*run,"inspect",data/"legacy.json","--preflight",fail=True)
before={f:digest(f) for f in data.rglob("*") if f.is_file()}
manager=dist/"lifecycle.py"
new=("install",archive,"--checksums",dist/"SHA256SUMS","--activate")
manage(*new,"--confirm",cancel=True)
assert not (slots/"programs"/current).exists() and manage(*run,"--version")==old_version
manage("install",archive,"--sha256","0"*64,"--activate",fail=True)
assert manage(*run,"--version")==old_version
manage(*new)
assert manage(*run,"--version")==b"Kinet 0.12.1"
program=slots/"programs"/current/"kinet.pyz"
assert digest(program)==digest(dist/"kinet-0.12.1.pyz")
if previous == "0.12.0":
    import json
    source=data/"legacy.json"
    check=json.loads(manage(*run,"inspect",source,"--preflight"))
    assert check["file_sha256"] == before[source]
    history=("replay",source,"--speed","0","--limit","1","--history","kinet.history/1")
    row=json.loads(manage(*run,*history,before[source]))
    assert row["predictor_visible_ns"] is None and row["predictor_delivery_ns"] is None
    assert not manage(*run,*history,"0"*64,fail=True)
studio=data/"合成 观测"
manage(*run,"desk","studio",studio)
manage(*run,"desk","studio",studio,fail=True)
trial=data/"workflow"
entry=program.with_name("Kinet.exe") if args.native else program
subprocess.run([*py,ROOT/"tools/desk_workbench_trial.py",trial,entry],check=True,timeout=240,cwd=work)
for name in ("validated.json","review.html","desk_workbench.mjs","desk_projection.mjs"):
    assert digest(studio/name)==digest(trial/"view"/name)
if args.browser:
    subprocess.run(["node",ROOT/"tools/ui-smoke.mjs",trial/"view/review.html","workbench"],
                   check=True,timeout=180,cwd=ROOT)
clock=digest(studio/"raw/clocks.json")
manage(*run,"desk","verify",studio/"raw",clock,"--receipt",trial/"5.json")
manage(*run,"desk","export",studio/"raw",clock,"--receipt",trial/"5.json","--out",data/"checked")
for f in (trial/"export").iterdir():
    assert digest(data/"checked"/f.name)==digest(f)
assert all(digest(f)==v for f,v in before.items())
saved={f:digest(f) for f in data.rglob("*") if f.is_file()}
manage("rollback")
assert manage(*run,"--version")==old_version
manage(*run,"desk","--help",fail=previous == "0.11.0")
if previous == "0.12.0":
    assert json.loads(manage(*run,"replay",source,"--speed","0","--limit","1")) == row["event"]
    assert not manage(*run,*history,before[source],fail=True)
    original=data/"original"/"raw"
    manage(*run,"desk","verify",original,digest(original/"clocks.json"),"--receipt",trial/"5.json")
manage(*run,"observations","review",climate/"observations.csv",climate/"mapping.json",
       digest(climate/"observations.csv"),digest(climate/"mapping.json"),work/"old-restored")
manage("activate",current)
manage(*run,"desk","verify",studio/"raw",clock,"--receipt",trial/"5.json")
manage("rollback")
manage("uninstall",current)
if previous == "0.12.0":
    manager=old/"lifecycle.py"
    assert manage(*run,"--version")==old_version
manage("uninstall",prior,"--deactivate")
assert all(digest(f)==v for f,v in saved.items())
print("System candidate",kind,digest(archive),"cancel, bad pin, upgrade, rollback, reactivation, uninstall retained",len(saved))
