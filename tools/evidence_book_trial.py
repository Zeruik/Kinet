"""Local CLI chain and optional Tk acceptance. Synthetic data only."""
from pathlib import Path
import sys
from copy import deepcopy
import subprocess

if not __debug__:
    raise SystemExit("enable assertions")
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tools import evidence_book as eb

out=Path(sys.argv[1]).resolve()
out.mkdir()
book=out/"book.json"
pin="2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454"
binding=[eb.SESSION,"desk-a"]
args=[book,pin,*binding]
flag="--accept-bounds"


def call(*args,fail=None):
    p=subprocess.run([sys.executable,"-I","-B","-S","-X","utf8",root/"tools/evidence_book.py",*args],
                     capture_output=True,timeout=20)
    if fail:
        assert p.returncode and fail in p.stderr and b"Traceback" not in p.stderr,p.stderr
    else:
        assert p.returncode==0,p.stderr
    return p.stdout


assert pin.encode() in call("demo",book)
raw=book.read_bytes()
times=[6000000,6150000,6200000,6300000,6500000,6600000,7000000]
locks=[]
expected=[[1,6],[1,2,3,6],[2,3,6],[2,6],[1,2,6],[],[1,2,3,6]]
for i,t in enumerate(times):
    path=out/f"lock{i}.json"
    call(*(["extend",*args,locks[-1]] if i else ["lock",*args]),str(t),path,flag)
    locks.append(path)
    result=eb.verify(raw,pin,*binding,path.read_bytes())
    assert [f["seq"] for f in result["assessment"]["window"]["features"]]==expected[i]
    call("window",*args,path,out/f"window{i}.json",flag)
    print(t,expected[i],result["head"][:12])

first=locks[0].read_bytes()
call("verify",*args,locks[0],flag)
call("extend",*args,locks[0],"6000000",out/"bad",flag,fail=b"order")
call("lock",*args,"7000000",locks[0],flag,fail=b"FileExistsError")
call("verify",book,pin,eb.SESSION,"desk-b",locks[0],flag,fail=b"reader")
fake=out/"fake.json"
fake.write_bytes(first.replace(b"eligible",b"unknown"))
call("verify",*args,fake,flag,fail=b"prefix changed")
call("verify",*args,out/"window0.json",flag,fail=b"lock")
assert first==locks[0].read_bytes() and raw==book.read_bytes() and not (out/"bad").exists()


def chain(b):
    head=eb.sha(eb.pack(b["base"]))
    for c in b["changes"]:
        c["previous"]=head
        head=eb.sha(eb.pack(c))
    return eb.pack(b)


def evaluate(b,t=7000000):
    data=eb.pack(b)
    return eb.evaluate(data,eb.sha(data),*binding,t)


# A genuinely shorter ledger and a changed future must yield the identical early lock.
base=eb.sample()
for i,path in enumerate(locks):
    small=dict(base,changes=[e for e in base["changes"] if e["at"]<=times[i]])
    assert eb.pack(evaluate(small,times[i]))==path.read_bytes()
changed=deepcopy(base)
changed["changes"][-1]["replacement"]["upper"]=2400000
assert eb.pack(evaluate(changed,6600000))==locks[5].read_bytes()
assert eb.pack(evaluate(changed))!=locks[6].read_bytes()
back=deepcopy(base)
back["changes"][0]["at"]=5900000
backraw=chain(back)
try:
    eb.extend(backraw,eb.sha(backraw),*binding,7100000,first)
    raise AssertionError("backfill")
except ValueError as e:
    assert "prefix changed" in str(e)
for pos,k,v in [(0,"previous","0"*64),(1,"at",6200000),(2,"reader","desk-b"),
                (3,"session","0"*32),(4,"epoch",2),(2,"seq",2),(2,"at",6500001),
                (0,"seq",0),(1,"op","suspend")]:
    c=deepcopy(base)
    c["changes"][pos][k]=v
    if k!="previous":
        chain(c)
    try:
        evaluate(c)
        raise AssertionError(k)
    except ValueError:
        pass
for old in [base["base"],{"schema":"kinet.rdj1-review/1"},{"schema":"kinet.rn1-history/1"}]:
    try:
        evaluate(old)
        raise AssertionError("foreign schema")
    except ValueError:
        pass
print("CLI chain, prefix invariance, changed future, backfill, wrong bindings, foreign inputs passed")
if "--tk" not in sys.argv:
    sys.exit(0)
from tools.evidence_book_gui import Book,Tk
from unittest.mock import patch

errors=[]


def start(prior):
    w=Tk()
    w.report_callback_exception=lambda *info:errors.append(info)
    ui=Book(w)
    for v,x in zip(ui.inputs,[*args,prior,"6200000"]):
        v.set(str(x))
    w.update()
    assert w.winfo_ismapped()
    return w,ui


w,ui=start(locks[0])
def click(key):
    ui.actions[key].invoke()
    w.update()
    assert not errors,errors


click("verify")
assert ui.current and "6000000" in ui.status.get()
click("preview")
assert ui.actions["save"].instate(["disabled"])
assert "撤回" in ui.log.get() and "撤回" in str(ui.table.item(ui.table.get_children()[0],"values"))
ui.box.invoke()
saved=out/"gui-lock.json"
with patch("tkinter.filedialog.asksaveasfilename",side_effect=["",saved,locks[0]]):
    click("save")
    assert "取消" in ui.status.get()
    click("save")
    assert saved.read_bytes()==locks[2].read_bytes()
    click("save")
    assert "FileExistsError" in ui.status.get()
w.destroy()
w,ui=start(saved)
click("verify")
assert "6200000" in ui.status.get() and "撤回" in ui.log.get()
ui.box.invoke()
with patch("tkinter.filedialog.asksaveasfilename",return_value=out/"gui-window.json"):
    click("export")
assert (out/"gui-window.json").read_bytes()==(out/"window2.json").read_bytes()
for j,reason in [(3,"可用上界晚于确认"),(5,"映射已暂停"),(6,"可用")]:
    ui.inputs[4].set(str(locks[j]))
    assert not ui.current and not ui.accept.get()
    click("verify")
    assert reason in str(ui.table.item(ui.table.get_children()[2],"values"))
ui.inputs[4].set(str(fake))
click("verify")
assert not ui.current and "不一致" in ui.status.get()
w.destroy()
assert locks[0].read_bytes()==first and book.read_bytes()==raw
print("Tk reopen, rejection reasons, immutable old lock, cancel, save, export and tamper rejection passed")
