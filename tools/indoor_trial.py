"""Exercise the extracted candidate only. No import from a source checkout."""
from pathlib import Path
import subprocess
import sys
from hashlib import sha256
from zipfile import ZipFile
from io import BytesIO
import json
import shutil
import os

if not __debug__:
    raise SystemExit("assertions required")
bundle=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir()
sha=lambda b:sha256(b).hexdigest()
blob=bundle.read_bytes()
assert sha(blob)=="316316a5808bd335202214d47969a94f39f69e9d7b2af97e4313d8966dffa54b","unknown candidate"
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import inspect_text
sys.path.pop(0)
with ZipFile(BytesIO(blob)) as z:
    assert all(not Path(n).is_absolute() and ".." not in Path(n).parts and "\\" not in n for n in z.namelist())
    files={n:z.read(n) for n in z.namelist()}
    sums=files.pop("SHA256SUMS")
    assert sums=="".join(f"{sha(b)}  {n}\n" for n,b in sorted(files.items())).encode()
    with ZipFile(BytesIO(files["Kinet-Indoor.pyz"])) as app:
        members={"Kinet-Indoor.pyz!/"+n:app.read(n) for n in app.namelist()}
    sbom=json.loads(files.pop("SBOM.cdx.json"))
    assert {x["name"]:x["hashes"][0]["content"] for x in sbom["components"]}=={
        n:sha(b) for n,b in {**files,**members}.items()}
    assert "LICENSE" in files and "EXAMPLE-LICENSE" in files and "NOTICE" in files
    for b in [*files.values(),*members.values()]:
        if not b.startswith(b"PK"):
            assert not list(inspect_text(b.decode("utf8")))
    z.extractall(out)
app=out/"Kinet-Indoor.pyz"
cmd=[sys.executable,"-I","-B","-S","-X","utf8"]


def run(*args,fail=None):
    r=subprocess.run([*cmd,app,*args],cwd=out,capture_output=True,timeout=25)
    if fail:
        assert r.returncode and fail in r.stderr and b"Traceback" not in r.stderr,r.stderr
    else:
        assert r.returncode==0,(args,r.stderr)
    return r.stdout


assert sbom["metadata"]["component"]["version"]==run("--version").decode().strip()
run("demo","room")
shutil.copytree(out/"room",out/"copy")
def hashes(folder):
    return {p.relative_to(folder):sha(p.read_bytes()) for p in folder.rglob("*") if p.is_file()}


before=hashes(out/"room")
archive="room/history/archive.rn1"
filepin="820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f"
pin="3d1f90ce67d6b42a060ab2a62b6ed89b890f637cf545e2f492aa40c03a79ef46"
slot=["--slot","abcdef0123456789"*2,"ordinary"]
history="--history-only"
for name,p,options in [("plain",filepin,[]),("slot",pin,slot)]:
    run("history",archive,p,name,*options,history)
    run("reopen",archive.replace("room","copy"),p,name,*options,history)
    obj=json.loads((out/name).read_bytes())
    assert obj["causal_features"]==0 and obj["authorization"]=="not_inferred"
    assert len(obj["archive"]["rows"])==9 and obj["archive"]["delivery_unknown"]==9
    if options:
        assert sum(x["processing"]=="confirmed" for x in obj["journal"]["rows"])==4
    else:
        assert obj["journal"] is None
run("history",archive,pin,"bad","--slot","0"*32,"ordinary",history,fail=b"pin")
run("reopen",archive,filepin,"slot",history,fail=b"mismatch")
book="room/independent/book.json"
bp="2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454"
session="0123456789abcdef"*2
scope=[bp,session,"desk-a"]
flag="--accept-bounds"
for old in ("plain","slot",archive):
    run("book","lock",old,sha((out/old).read_bytes()),session,"desk-a","6000000","bad",flag,fail=b"Refused")
run("history",book,filepin,"bad",history,fail=b"Refused")
run("book","lock",book,*scope,"6000000","initial",flag)
run("book","extend",book,*scope,"initial","6200000","withdrawn",flag)
run("book","verify",book.replace("room","copy"),*scope,"withdrawn",flag)
run("book","verify",book,bp,"0"*32,"desk-a","withdrawn",flag,fail=b"session")
run("book","verify",book,*scope,"slot",flag,fail=b"lock")
run("book","window",book,*scope,"withdrawn","features",flag)
assert [x["seq"] for x in json.loads((out/"features").read_bytes())["features"]]==[2,3,6]
run("book","extend",book,*scope,"withdrawn","6600000","paused",flag)
assert json.loads((out/"paused").read_bytes())["assessment"]["window"]["features"]==[]
run("history",archive,filepin,book,history,fail=b"FileExistsError")
assert not (out/"bad").exists()
# Stop this disposable child after flush, before publication. Never signal another process.
program="""import sys,os
sys.path.insert(0,sys.argv[1])
from tools.indoor_save import save
sync=os.fsync
def stop(fd):
    sync(fd)
    if sys.argv[2]=='crash':
        os._exit(73)
    raise OSError('simulated flush failure')
os.fsync=stop
try:
    save('pending',b'synthetic')
except OSError as e:
    assert str(e)=='simulated flush failure'
    sys.exit(74)
"""
for mode,code in [("error",74),("crash",73)]:
    p=subprocess.run([*cmd,"-c",program,app,mode],cwd=out,timeout=15)
    assert p.returncode==code and not (out/"pending").exists()
    assert len(list(out.glob(".kinet-*.partial")))==int(mode=="crash")
run("book","window",book,*scope,"withdrawn","pending",flag)
assert (out/"pending").read_bytes()==(out/"features").read_bytes()
print("Packaged CLI, inventory",len(sbom["components"]),"history 9/0, confirmations 4/0, independent 2/3/0, copy, scope, crash and retry passed")

if "--tk" in sys.argv:
    from unittest.mock import patch
    sys.path.insert(0,str(app))
    import tkinter as tk
    from tools import indoor_gui as gui
    assert str(app) in gui.__file__
    errors=[]
    def start():
        w=tk.Tk()
        w.report_callback_exception=lambda *x:errors.append(x)
        tabs,h,b=gui.create(w)
        w.update()
        assert w.winfo_ismapped()
        return w,tabs,h,b

    def press(panel,name):
        panel.actions[name].invoke()
        w.update()
        assert not errors,errors

    w,tabs,h,b=start()
    for v,x in zip(h.vars,[out/archive,pin,*slot[1:]]):
        v.set(str(x))
    press(h,"preview")
    assert not h.current
    h.check.invoke()
    press(h,"preview")
    assert h.current==(out/"slot").read_bytes()
    with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",out/"gui-history"]):
        press(h,"save")
        assert "取消" in h.status.get()
        press(h,"save")
    tabs.select(1)
    w.update()
    assert not h.current and not h.consent.get()
    for v,x in zip(b.inputs,[out/"gui-history",sha((out/"gui-history").read_bytes()),session,"desk-a","","6000000"]):
        v.set(str(x))
    press(b,"preview")
    assert not b.current
    for v,x in zip(b.inputs,[out/book,*scope,out/"initial","6200000"]):
        v.set(str(x))
    press(b,"preview")
    assert "撤回" in b.log.get()
    b.box.invoke()
    with patch("tkinter.filedialog.asksaveasfilename",return_value=out/"gui-lock"):
        press(b,"save")
    assert (out/"gui-lock").read_bytes()==(out/"withdrawn").read_bytes()
    w.destroy()
    w,tabs,h,b=start()
    for v,x in zip(h.vars,[out/archive,pin,*slot[1:]]):
        v.set(str(x))
    h.check.invoke()
    with patch("tkinter.filedialog.askopenfilename",return_value=out/"gui-history"):
        press(h,"reopen")
    assert "复验一致" in h.status.get()
    tabs.select(1)
    w.update()
    for v,x in zip(b.inputs,[out/book,*scope,out/"gui-lock"]):
        v.set(str(x))
    press(b,"verify")
    assert b.current and "撤回" in b.log.get()
    b.box.invoke()
    with patch("tkinter.filedialog.asksaveasfilename",return_value=out/"gui-export"):
        press(b,"export")
    assert (out/"gui-export").read_bytes()==(out/"features").read_bytes()
    tabs.select(0)
    w.update()
    assert not b.current and not b.accept.get()
    w.destroy()
    print("Packaged Tk tab isolation, consent, cancellation, reopen, withdrawal and exact exports passed")
assert hashes(out/"room")==hashes(out/"copy")==before
print("Inputs unchanged",sha(bundle.read_bytes()))
