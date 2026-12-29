"""Synthetic-only handoff. A reviewed, detached ticket is required in addition to the data."""
import argparse
import re
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk_dataset as ds
from tools.desk import check,fields,number,read,pack,sha,decode
from tools.indoor_save import save

SCOPE="synthetic-tabletop-inspection"
MAP="kinet.tabletop-approval/1"
TICKET="kinet.tabletop-ticket/1"
RECEIPT="kinet.tabletop-received/1"


def load(path,pin,limit=65536):
    raw=read(path.parent,path.name,limit)
    check(sha(raw)==pin,"independent digest mismatch")
    obj=decode(raw)
    check(type(obj) is dict and pack(obj)==raw,"canonical object required")
    return obj


def permissions(plan,policy,source_pin):
    fields(plan,"schema sessions")
    fields(policy,"schema scope source_sha256 approvals")
    check(plan["schema"]==ds.PLAN and sha(pack(plan))==source_pin==policy["source_sha256"],"wrong source")
    check(policy["schema"]==MAP and policy["scope"]==SCOPE,"no review permission")
    src=plan["sessions"]
    rules=policy["approvals"]
    check(type(src) is list and type(rules) is list and 2<=len(src)==len(rules)<=16,"roster")
    groups,ids={},set()
    for s,r in zip(src,rules):
        fields(s,ds.IDENTITY+" known_ms withdrawn_ms clock_sha256 ledger_sha256")
        ds.identity(s,groups,ids)
        fields(r,ds.IDENTITY+" clock_sha256 approved_ms withdrawn_ms")
        for k in ("session","group","split","clock_sha256"):
            check(s[k]==r[k],"scope mismatch: "+k)
        for k in ("clock_sha256","ledger_sha256"):
            check(isinstance(s[k],str) and re.fullmatch("[0-9a-f]{64}",s[k]),"digest")
        for record,key in ((s,"known_ms"),(r,"approved_ms")):
            a,b=record[key],record["withdrawn_ms"]
            if a is not None:
                number(a)
            if b is not None:
                check(a is not None and number(b)>a,"withdrawal order")


def availability(s,r,t):
    # Both evidence and mapping must have been known. No later approval revives a withdrawal.
    starts=[s["known_ms"],r["approved_ms"]]
    start=None if None in starts else max(starts)
    stop=min((v for v in (s["withdrawn_ms"],r["withdrawn_ms"]) if v is not None),default=None)
    if start is None or start>t or (stop is not None and stop<=start):
        return None,None
    return start,stop if stop is not None and stop<=t else None


def prefix(cut,t):
    check(1000<=t<=cut["cut_ms"] and t%1000==0,"prefix")
    sessions=[]
    for s in cut["sessions"]:
        row=dict(s,frames=s["frames"][:t//1000])
        for key in ("known_ms","withdrawn_ms"):
            if row[key] is not None and row[key]>t:
                row[key]=None
        sessions.append(row)
    return dict(cut,cut_ms=t,sessions=sessions)


def ticket_check(ticket,source_pin):
    fields(ticket,"schema sources approval cuts")
    check(ticket["schema"]==TICKET,"expected review ticket")
    permissions(ticket["sources"],ticket["approval"],source_pin)
    cuts=ticket["cuts"]
    check(type(cuts) is list and 1<=len(cuts)<=64,"cut list")
    last=0
    for row in cuts:
        fields(row,"at_ms digest")
        last=number(row["at_ms"],last+1,64000)
        check(last%1000==0 and isinstance(row["digest"],str) and re.fullmatch("[0-9a-f]{64}",row["digest"]),"cut entry")


def receive(ticket,cut,source_pin):
    ticket_check(ticket,source_pin)
    total=ds.validate(cut)
    entries=ticket["cuts"]
    check(cut["cut_ms"]==entries[-1]["at_ms"],"unexpected decision")
    plan=ticket["sources"]["sessions"]
    check(len(plan)==len(cut["sessions"]),"missing session")
    summary=[]
    for s,r,c in zip(plan,ticket["approval"]["approvals"],cut["sessions"]):
        check(all(c[k]==s[k] for k in ds.IDENTITY.split()),"wrong session or split")
        check((c["known_ms"],c["withdrawn_ms"])==availability(s,r,cut["cut_ms"]),"mapping not approved")
        summary.append(dict(session=c["session"],group=c["group"],split=c["split"],
            frames=[[f["decision_ms"],f["status"],len(f["items"])] for f in c["frames"]]))
    for row in entries:
        check(sha(pack(prefix(cut,row["at_ms"])))==row["digest"],"locked prefix mismatch")
    return dict(schema=RECEIPT,source_sha256=source_pin,ticket_sha256=sha(pack(ticket)),
                cut_sha256=entries[-1]["digest"],at_ms=cut["cut_ms"],records=total,sessions=summary)


def transition(old,policy):
    # Approval changes only append information after the last sealed decision.
    frozen=old["cuts"][-1]["at_ms"]
    for a,b in zip(old["approval"]["approvals"],policy["approvals"]):
        for k in ("approved_ms","withdrawn_ms"):
            if a[k]!=b[k]:
                check(a[k] is None and number(b[k])>frozen,"backdated or replaced approval")


def issue(root,source_pin,approval,approval_pin,t,dest,prior=None,prior_pin=None):
    plan=load(root/"sources.json",source_pin)
    policy=load(approval,approval_pin)
    permissions(plan,policy,source_pin)
    check(bool(prior)==bool(prior_pin),"prior and independent pin required together")
    previous=[]
    if prior:
        old=load(prior,prior_pin)
        ticket_check(old,source_pin)
        check(t>old["cuts"][-1]["at_ms"],"later cut required")
        previous=old["cuts"]
        transition(old,policy)
    cut,_=ds.produce(root,source_pin,t)
    for s,r,c in zip(plan["sessions"],policy["approvals"],cut["sessions"]):
        c["known_ms"],c["withdrawn_ms"]=availability(s,r,t)
        for f in c["frames"]:
            f["status"]=ds.state(c,f["decision_ms"])
            if f["status"]!="active":
                f["items"]=[]
    raw=pack(cut)
    ticket=dict(schema=TICKET,sources=plan,approval=policy,
                cuts=previous+[dict(at_ms=t,digest=sha(raw))])
    receive(ticket,cut,source_pin)
    encoded=pack(ticket)
    check(len(encoded)<=65536 and len(raw)<=ds.MAX,"handoff limit")
    dest.mkdir()
    save(dest/"causal.json",raw)
    # Ticket last. A partial directory is never a complete handoff.
    save(dest/"ticket.json",encoded)
    return sha(encoded)


def review(path,data,source_pin,ticket_pin,authorized,previous=None,previous_pin=None):
    check(authorized is True,"authorization unknown")
    ticket=load(path,ticket_pin)
    ticket_check(ticket,source_pin)
    if len(ticket["cuts"])>1:
        check(previous and previous_pin,"independent previous ticket required")
        old=load(previous,previous_pin)
        ticket_check(old,source_pin)
        check(ticket["cuts"][:-1]==old["cuts"],"previous locks differ")
        transition(old,ticket["approval"])
    else:
        check(previous is None and previous_pin is None,"unexpected branch restart")
    cut=load(data,ticket["cuts"][-1]["digest"],ds.MAX)
    return receive(ticket,cut,source_pin)


def demo(root):
    from tools.desk_dataset_sample import demo as generate
    root.mkdir()
    source=generate(root/"origin")
    plan=load(root/"origin/sources.json",source)
    policies=[]
    for i,s in enumerate(plan["sessions"]):
        meta={k:s[k] for k in ("session","group","split","clock_sha256")}
        policies.append(dict(meta,approved_ms=[0,0,1500,None][i],withdrawn_ms=None))
    policy=dict(schema=MAP,scope=SCOPE,source_sha256=source,approvals=policies)
    a=root/"approval.json"
    save(a,pack(policy))
    first=issue(root/"origin",source,a,sha(pack(policy)),3000,root/"first")
    policies[0]["withdrawn_ms"]=4000
    policies[3]["approved_ms"]=4100
    b=root/"revision.json"
    save(b,pack(policy))
    second=issue(root/"origin",source,b,sha(pack(policy)),5000,root/"next",root/"first/ticket.json",first)
    return source,first,second


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("gui")
    sub.add_parser("demo").add_argument("folder",type=Path)
    c=sub.add_parser("issue")
    c.add_argument("folder",type=Path)
    c.add_argument("source_pin")
    c.add_argument("approval",type=Path)
    c.add_argument("approval_pin")
    c.add_argument("cut",type=int)
    c.add_argument("out",type=Path)
    c.add_argument("--prior",type=Path)
    c.add_argument("--prior-pin")
    c.add_argument("--authorized",action="store_true")
    c=sub.add_parser("receive")
    c.add_argument("ticket",type=Path)
    c.add_argument("data",type=Path)
    c.add_argument("source_pin")
    c.add_argument("ticket_pin")
    c.add_argument("--authorized",action="store_true")
    c.add_argument("--previous",type=Path)
    c.add_argument("--previous-pin")
    c.add_argument("--save",type=Path)
    c.add_argument("--verify",type=Path)
    a=p.parse_args()
    if a.op=="gui":
        from tools.tabletop_gui import launch
        launch()
    elif a.op=="demo":
        print(*demo(a.folder))
    elif a.op=="issue":
        check(a.authorized,"authorization unknown")
        print(issue(a.folder,a.source_pin,a.approval,a.approval_pin,a.cut,a.out,a.prior,a.prior_pin))
    else:
        result=pack(review(a.ticket,a.data,a.source_pin,a.ticket_pin,a.authorized,a.previous,a.previous_pin))
        if a.verify:
            check(read(a.verify.parent,a.verify.name)==result,"receipt mismatch")
        if a.save:
            save(a.save,result)
        sys.stdout.buffer.write(result)


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,OSError,IndexError,RecursionError) as exc:
        raise SystemExit("unknown / refused: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
