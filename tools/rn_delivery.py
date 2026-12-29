"""Preview 2, one closed synthetic slot. No clock conversion or causal output."""
import argparse
import json
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.rn_history import BODY, FILE, AGE, decode, digest, canonical, read, require

SLOTS={"ordinary":1,"humidity":2,"lagging":1}


def inspect(raw,events,marks,session,reader,pin):
    require(reader in SLOTS and re.fullmatch("[0-9a-f]{32}",session),"reader or session")
    require(len(events)<=16384 and 36<=len(marks)<=504 and len(marks)%36==0,"journal size")
    history=decode(raw,FILE,BODY)
    kind=SLOTS[reader]
    rows=[r for r in history["rows"] if r["kind"]==kind]
    binding=["RDJ1",BODY,session,reader,kind]
    require(pin==digest(canonical(binding+[FILE,digest(events),digest(marks)])),"independent pin")
    facts=[dict(seq=r["seq"],delivery="unknown",processing="unknown",at_sim_ns=None,
                offer_elapsed_ns=None,ack_elapsed_ns=None,predictor_available_ns=None) for r in rows]
    index=through=elapsed=at=0
    pending=terminal=None
    base=dict(session=session,reader=reader,kind=kind,generation=1)
    for i in range(0,len(marks),36):
        end=int.from_bytes(marks[i:i+4],"big")
        frame=events[index:end]
        require(index<end<=len(events) and digest(frame)==marks[i+4:i+36].hex(),"frame marker")
        index=end
        if not i:
            require(frame==canonical(binding),"wrong slot")
            continue
        require(not terminal,"after terminal")
        pair=json.loads(frame.decode("ascii"))
        require(type(pair)==list and len(pair)==2 and type(pair[1])==dict,"packet")
        ns,event=pair
        require(type(ns)==int and elapsed<=ns<2**53,"offer clock")
        elapsed=ns
        op=event.get("event")
        if op=="processed":
            require(pending and frame==canonical([ns,dict(base,schema="RDR1",event=op,seq=pending)]),
                    "unmatched processing")
            facts[pending-1].update(processing="confirmed",ack_elapsed_ns=str(ns))
            pending=None
            continue
        pending=None
        now=event.get("at")
        require(type(now)==int and at<=now<2**53,"sim clock")
        at=now
        expected=dict(base,schema="RFM1",event=op,at=at)
        if op=="end":
            require(through==len(rows) and now>=51000000,"early end")
            expected.update(through=through,sha256=BODY)
            terminal=op
        elif op=="revoked":
            expected.update(cursor=through,through=through,missing={})
            terminal=op
        else:
            seq=through+1
            last=event.get("last") if op=="gap" else seq
            require(type(last)==int and seq<=last<=len(rows),"sequence")
            row=rows[last-1]
            capture,visible=int(row["capture_ns"]),int(row["source_visible_ns"])
            require(now>=visible,"before visibility")
            if op=="gap":
                causes=event.get("causes")
                require(type(causes)==dict and set(causes)<={"closed","paused","overflow"}
                        and all(type(v)==int and v>0 for v in causes.values())
                        and sum(causes.values())==last-through,"gap")
                expected.update(first=seq,last=last,causes=causes)
            elif now-capture>=AGE:
                expected.update(event="expired",seq=seq,
                                reason="source_late" if visible-capture>=AGE else "queue_age")
            else:
                expected.update(event="observation",seq=seq,row=dict(schema="RN1",source="lab",
                    event="measurement",kind=kind,seq=seq,capture=capture,visible=visible,
                    value=row["raw_value"],unit=row["raw_unit"],at=visible))
                pending=seq
            for fact in facts[through:last]:
                fact.update(delivery="delivered" if pending else expected["event"],
                            processing="unknown" if pending else "not_invoked",
                            at_sim_ns=str(now),offer_elapsed_ns=str(ns))
                if "reason" in expected:
                    fact["reason"]=expected["reason"]
            through=last
        require(frame==canonical([ns,expected]),"event or row mismatch")
    require(index==len(events) and terminal,"open or trailing journal")
    return dict(schema="kinet.rdj1-review/1",binding=binding,pin=pin,archive=FILE,
                events=digest(events),marks=digest(marks),terminal=terminal,current="unknown",
                causal_features=0,rows=facts)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("session")
    p.add_argument("reader",choices=SLOTS)
    p.add_argument("pin")
    p.add_argument("output",type=Path)
    p.add_argument("--history-only",required=True,action="store_true")
    a=p.parse_args()
    slot=a.folder/a.reader
    result=inspect(read(a.folder/"archive.rn1"),read(slot/"events",16384),read(slot/"marks",504),
                   a.session,a.reader,a.pin)
    with a.output.open("xb") as f:
        f.write(canonical(result))
    print(a.reader,result["terminal"],"confirmed",
          sum(r["processing"]=="confirmed" for r in result["rows"]),"causal features 0")


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,RecursionError) as exc:
        raise SystemExit("RDJ1 refused: "+(str(exc) if type(exc)==ValueError else type(exc).__name__))
