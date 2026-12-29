"""Synthetic, offline interoperability checks. Never load or execute external SDK code."""
from pathlib import Path
import json
import subprocess
import sys

if not __debug__:
    raise SystemExit("Checks required")
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tools import rn_history as rn
from tools.desk import plan

out=Path(sys.argv[1]).resolve()
cli=[sys.executable,"-I","-S","-B","-X","utf8",root/"tools/rn_history.py"]
js=["node",root/"tools/rn_history.mjs"]


def run(cmd,fail=None):
    p=subprocess.run(cmd,cwd=root,capture_output=True,timeout=25)
    if fail:
        assert p.returncode and fail in p.stderr and b"Traceback" not in p.stderr,p.stderr[:240]
    else:
        assert not p.returncode,p.stderr[:240]
    return p.stdout


def seal(body):
    return b"RN1-HISTORY\n"+body+b"END "+rn.digest(body).encode()+b"\n"


run([*cli,"demo",out])
src=out/"room.rn1"
raw=src.read_bytes()
assert len(raw)==389 and rn.digest(raw)=="820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f"
report=out/"history.json"
run([*cli,"import",src,rn.FILE,report,"--body-sha256",rn.BODY])
run([*cli,"verify",src,rn.FILE,report])
run([*js,src,rn.FILE,report])
run([*cli,"verify",src,"-",report,"--body-sha256",rn.BODY])
run([*js,src,rn.BODY,report,"body"])
run([*js,src,rn.FILE,report,"body"],b"body digest")
run([*cli,"verify",src,"-",report],b"trusted digest required")
original=report.read_bytes()
r=json.loads(original)
assert (r["delivery_unknown"],r["causal_features"],r["outside_budget"])==(9,0,1)
assert [e["seq"] for e in r["rows"] if e["outside_budget"]]==[4]
assert [e["value"] for e in r["rows"] if e["kind"]==2]==["45.000","45.100","45.200"]
assert all(e[k] is None for e in r["rows"] for k in ("received_ns","processed_ns","predictor_available_ns"))
run([*cli,"import",src,rn.FILE,report],b"exists")
run([*cli,"import",src,rn.FILE,src],b"exists")
bad=out/"bad.json"
r["rows"][0]["received_ns"]="1000000"
bad.write_bytes(rn.canonical(r))
run([*cli,"verify",src,rn.FILE,bad],b"report mismatch")
run([*js,src,rn.FILE,bad],b"report mismatch")
run([*cli,"verify",src,rn.FILE,report,"--body-sha256",rn.FILE],b"body digest")
run([*cli,"verify",src,rn.BODY,report],b"whole-file")
run([*js,src,rn.BODY,report],b"file digest")
try:
    plan(original)
except ValueError:
    pass
else:
    raise AssertionError("unexpected Desk plan acceptance")

first=b"RN1 lab 1 1 10 30 20000\n"
cases=[
    (raw[:-1],b"incomplete"),(raw+b"extra\n",b"seal"),(raw.replace(b"21000",b"21100"),b"seal"),
    (raw.replace(b"\n",b"\r\n"),b"incomplete"),(seal(first.replace(b"lab",b"other")),b"source"),
    (seal(b"RN1 lab 3 1 1 1 1\n"),b"source"),(seal(first+first),b"sequence"),
    (seal(first+b"RN1 lab 1 3 20 40 0\n"),b"sequence"),
    (seal(first+b"RN1 lab 1 2 10 40 0\n"),b"clock"),
    (seal(first+b"RN1 lab 2 1 2 29 0\n"),b"clock"),
    (seal(b"RN1 lab 1 1 4 3 0\n"),b"clock"),(seal(b"RN1 lab 2 1 0 0 100001\n"),b"range"),
    (seal(b"RN1 lab 1 1 0 0 -273151\n"),b"range"),
    (seal(b"RN1 lab 2 1 0 9223372036854775808 0\n"),b"clock"),
    (seal(first.replace(b"10 ",b"010 ")),b"source"),(b"x"*262145,b"size"),
    (seal(first*2049),b"count")]
for i,(b,why) in enumerate(cases):
    path=out/f"bad-{i}.rn1"
    path.write_bytes(b)
    dest=out/"forbidden.json"
    run([*cli,"import",path,rn.digest(b),dest],b"RN1 refused")
    run([*js,path,rn.digest(b),report],why)
    assert not dest.exists()

# Same epoch, exact integers beyond JS Number, both sides of the exclusive boundary.
base=2**63-30000000
body=b""
for i,age in enumerate((7999999,8000000,8000001)):
    t=base+10000000*i
    body+=f"RN1 lab 1 {i+1} {t} {t+age} -1\n".encode()
body+=b"RN1 lab 2 1 9223372036854775807 9223372036854775807 100000\n"
large=out/"edge.rn1"
large.write_bytes(seal(body))
pin=rn.digest(large.read_bytes())
edge=out/"edge.json"
run([*cli,"import",large,pin,edge])
run([*js,large,pin,edge])
events=json.loads(edge.read_bytes())["rows"]
assert [e["outside_budget"] for e in events]==[False,True,True,False]
assert events[0]["value"]=="-0.001" and events[-1]["capture_ns"]==str(2**63-1)
assert src.read_bytes()==raw and report.read_bytes()==original
print("RN1 389 bytes, 9 history, 1 over or at limit, 9 delivery unknown, 0 features")
print("RN1 17 malformed archives refused twice, exact int63, separate pins, forged evidence rejected")
