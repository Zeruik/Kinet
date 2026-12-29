"""Synthetic fixtures. Explicit scripted review choices for this example only."""
from tools.desk import pack,sha,decode,write,identity
from tools import desk_workbench as wb,desk_clock as clock


def demo(folder,anchor=3001,future=0):
    folder.mkdir()
    sessions=[]
    for n,(group,split,known,stop) in enumerate([
        ("bench1","development",0,None),("bench1","development",0,3000),
        ("bench2","holdout",0,None),("bench3","holdout",None,None)]):
        name=f"room{n}"
        data=clock.demo()
        plan=decode(data["plan.json"])
        keys={}
        for stream,meta in plan["streams"].items():
            path=stream+".jsonl"
            lines=[]
            for line in data[path].splitlines():
                row=decode(line)
                if row["value"] is not None:
                    row["value"]+=n*12+(future if row["received_ms"]>=3000 else 0)
                keys[identity(row)]=sha(pack(row))
                lines.append(pack(row))
            data[path]=b"".join(lines)
            meta["sha256"]=sha(data[path])
        proofs=[decode(line) for line in data["proofs.jsonl"].splitlines()]
        for proof in proofs:
            proof["row_sha256"]=keys[identity(proof)]
        data["proofs.jsonl"]=b"".join(map(pack,proofs))
        plan["proofs_sha256"]=sha(data["proofs.jsonl"])
        data["plan.json"]=pack(plan)
        clocks=decode(data["clocks.json"])
        clocks["plan_sha256"]=sha(data["plan.json"])
        clocks["anchors"][-1]["confirmed_ms"]=anchor
        data["clocks.json"]=pack(clocks)
        path=folder/name
        write(path,data)
        pin=sha(data["clocks.json"])
        validated=wb.load(path,pin)
        first={"light-0":"anchor","mass-0":"anchor","surface-0":"anchor"}
        reset={"light-0":"anchor","mass-1":"reset","surface-0":"anchor"}
        third=dict(reset)
        if anchor is None or anchor>3000:
            third["mass-1"]="hold"
        fourth=dict(reset)
        if anchor is None or anchor>4000:
            fourth["mass-1"]="hold"
        ledger=pack(wb.replay(validated,[first,first,third,fourth,{}])[0])
        (path/"ledger.json").write_bytes(ledger)
        sessions.append(dict(session=name,group=group,split=split,known_ms=known,
                             withdrawn_ms=stop,clock_sha256=pin,ledger_sha256=sha(ledger)))
    raw=pack(dict(schema="kinet.tabletop-sources/1",sessions=sessions))
    (folder/"sources.json").write_bytes(raw)
    return sha(raw)
