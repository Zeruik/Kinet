"""Generate controlled, canonical packets from public numeric facts, not live observations."""
import copy
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise SystemExit("Enable assertions")
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent))
from tools.rn_history import sample,canonical,digest,BODY,FILE
from tools.rn_delivery_view import render

session="abcdef0123456789"*2
out=Path(sys.argv[1]).resolve()
out.mkdir()
(out/"review.html").write_bytes(render())
raw=sample()
cli=[sys.executable,"-I","-S","-B",base/"rn_delivery.py"]
js=["node",base/"rn_delivery.mjs"]


def packets(slot,delay=0):
    kind=2 if slot=="humidity" else 1
    common=dict(reader=slot,kind=kind,generation=1,session=session)
    frames=[["RDJ1",BODY,session,slot,kind]]

    def emit(event,**fields):
        schema="RDR1" if event=="processed" else "RFM1"
        frames.append([100*len(frames),dict(common,event=event,schema=schema,**fields)])

    if slot=="lagging":
        emit("gap",first=1,last=6,at=51000000,causes={"closed":6})
    else:
        for seq in range(1,7):
            t=(seq-1)*kind*10000000
            v=t+(8000000 if seq==4 else 1000000)
            at=v+(delay if seq==1 else 0)
            if at-t>=8000000:
                emit("expired",seq=seq,at=at,reason="source_late" if v-t>=8000000 else "queue_age")
            else:
                row=dict(kind=kind,seq=seq,capture=t,visible=v,at=v,event="measurement",
                         schema="RN1",source="lab",unit="mC" if kind==1 else "m%RH",
                         value=(21000 if kind==1 else 45000)+(seq-1)*100)
                emit("observation",seq=seq,row=row,at=at)
                if seq!=2:
                    emit("processed",seq=seq)
            if kind==2 and seq==2:
                emit("revoked",at=at,cursor=2,through=2,missing={})
                return frames
    emit("end",through=6,at=51000000,sha256=BODY)
    return frames


def run(cmd,ok):
    p=subprocess.run(cmd,capture_output=True,timeout=15)
    assert b"report mismatch" not in p.stderr,p.stderr
    assert (p.returncode==0 if ok else p.returncode and b"RDJ1 refused" in p.stderr),(cmd,p.stderr[:180])


def trial(name,frames,slot="ordinary",ok=False):
    folder=out/name
    target=folder/slot
    target.mkdir(parents=True)
    data=marks=b""
    for packet in frames:
        line=canonical(packet)
        data+=line
        marks+=len(data).to_bytes(4,"big")+bytes.fromhex(digest(line))
    if name=="truncated":
        marks=marks[:-1]
    if name=="extra":
        data+=b"x"
    if name=="marker":
        marks=bytes(36)+marks[36:]
    binding=["RDJ1",BODY,session,slot,2 if slot=="humidity" else 1]
    pin=digest(canonical(binding+[FILE,digest(data),digest(marks)]))
    files={folder/"archive.rn1":raw if name!="archive" else raw[:-1],
           target/"events":data,target/"marks":marks}
    for path,value in files.items():
        path.write_bytes(value)
    (folder/"pin").write_text(pin,encoding="ascii")
    report=folder/"report.json"
    args=[folder,session,slot,pin if name!="pin" else "0"*64,report]
    run(cli+args+["--history-only"],ok)
    assert report.exists()==ok
    if not ok:
        # Use a matching control report so a missing path cannot mask a reader error.
        args[-1]=out/"normal/report.json"
    run(js+args,ok)
    assert all(p.read_bytes()==v for p,v in files.items())
    if ok:
        import json
        r=json.loads(report.read_bytes())
        assert r["causal_features"]==0 and all(x["predictor_available_ns"] is None for x in r["rows"])
        if name=="normal":
            prior=report.read_bytes()
            run(cli+args+["--history-only"],False)
            assert report.read_bytes()==prior
        return r["rows"]


f=packets("ordinary")
normal=trial("normal",f,ok=True)
assert sum(r["processing"]=="confirmed" for r in normal)==4
assert normal[1]["processing"]=="unknown" and normal[3]["reason"]=="source_late"
assert all(r["delivery"]=="gap" for r in trial("slow",packets("lagging"),"lagging",True))
assert trial("stop",packets("humidity"),"humidity",True)[2]["delivery"]=="unknown"
assert trial("before",packets("ordinary",6999999),ok=True)[0]["delivery"]=="delivered"
assert trial("limit",packets("ordinary",7000000),ok=True)[0]["reason"]=="queue_age"
for name in ("truncated","extra","marker","archive","pin"):
    trial(name,f)
for name,i,key,value in [
    ("session",1,"session","0"*32),("reader",1,"reader","lagging"),("gen",1,"generation",2),
    ("kind",1,"kind",2),("order",1,"seq",2),("early",1,"at",999999),
    ("ack",2,"seq",2),("mix",2,"at",1000000),("body",-1,"sha256",FILE),
    ("replay",2,"event","history"),("boolean",1,"kind",True),("before_end",-1,"at",50000000)]:
    g=copy.deepcopy(f)
    g[i][1][key]=value
    trial(name,g)
g=copy.deepcopy(f)
g[1][1]["row"]["value"]+=1
trial("wrong_value",g)
g=copy.deepcopy(f)
g[2][0]=99
trial("rollback",g)
trial("open",f[:-1])
trial("duplicate",f[:2]+[f[1]]+f[2:])
trial("swapped",f,"lagging")
print("RDJ1 5 controls, 22 refusals per CLI, 4 confirmations, 1 processing unknown, 1 expired, 0 features")
