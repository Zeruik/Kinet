"""Desk clock review. Offline only. All times are relative to one experiment."""
import argparse
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk
from tools.desk import check, decode, fields, number, pack, read, sha

PROFILE="kinet.desk-clocks/1"
REVIEW="kinet.desk-approval/1"


def demo():
    data=desk.demo()
    anchors=[]
    def point(source,epoch,tick,ref_us,err,confirmed):
        anchors.append(dict(source=source,epoch=epoch,tick=tick,reference_us=ref_us,
                            error_us=err,confirmed_ms=confirmed))
    point("light",0,100,0,100,1)
    point("light",0,1100,1002000,100,1040)
    point("light",0,2100,2004000,100,2180)
    point("light",0,3100,3006000,100,3200)
    point("surface",0,0,300000,500,360)
    point("mass",0,0,20000,100,80)
    point("mass",1,0,2000000,100,3001)
    data["clocks.json"]=pack(dict(schema=PROFILE,plan_sha256=sha(data["plan.json"]),
                                  drift_ppm=dict(light=2000,mass=1000,surface=100),anchors=anchors))
    return data


def inputs(folder,pin):
    raw=read(folder,"clocks.json",65536)
    check(sha(raw)==pin,"clock file mismatch")
    c=decode(raw)
    fields(c,"schema plan_sha256 drift_ppm anchors")
    check(c["schema"]==PROFILE,"unknown clock version")
    # Reuse v1 raw line, epoch, unit and proof binding validation, never its fixed offsets or decisions.
    _,audit=desk.analyze(folder,c["plan_sha256"])
    p=audit["plan"]
    fields(c["drift_ppm"],"light mass surface")
    for v in c["drift_ppm"].values():
        number(v,0,10000)
    check(type(c["anchors"]) is list and len(c["anchors"])<=32)
    seen=set()
    for a in c["anchors"]:
        fields(a,"source epoch tick reference_us error_us confirmed_ms")
        name=a["source"]
        clock=p["streams"][name]["epochs"][number(a["epoch"],0,len(p["streams"][name]["epochs"])-1)]
        tick=number(a["tick"])
        check(tick*desk.STEP[clock["tick_unit"]]<=10**9)
        key=name,a["epoch"],tick
        check(key not in seen,"duplicate anchor")
        seen.add(key)
        ref=number(a["reference_us"])
        error=number(a["error_us"],0,10**6)
        if a["confirmed_ms"] is not None:
            check(ref+error<=1000*number(a["confirmed_ms"]),"anchor confirmed too early")
    check(len(audit["rows"])<=512 and p["windows"]<=64,"review limit")
    rows=[]
    for r in audit["rows"]:
        o=r["record"]
        unit=p["streams"][o["source"]]["epochs"][o["epoch"]]["tick_unit"]
        check(o["tick"]*desk.STEP[unit]<=10**9)
        check(o["received_ms"]<p["windows"]*p["width_ms"],"receipt outside review")
        rows.append(dict(**o,step_ms=desk.STEP[unit],confirmed_ms=r["confirmed_ms"]))
    return dict(clock_sha256=pin,clocks=c,width_ms=p["width_ms"],windows=p["windows"],rows=rows)


def bounds(o,anchors,ppm):
    # Integer microseconds, outward rounding. Only preceding ticks are admissible.
    intervals=[]
    for a in anchors:
        delta=(o["tick"]-a["tick"])*o["step_ms"]
        center=a["reference_us"]+delta*1000
        radius=a["error_us"]+(delta*ppm+999)//1000
        intervals.append((center-radius,center+radius))
    if not intervals:
        return None
    return [max(i[0] for i in intervals),min(i[1] for i in intervals)]


def assess(o,c,margin,start,end):
    source=o["source"]
    domain=[a for a in c["anchors"] if a["source"]==source and a["epoch"]==o["epoch"]
            and a["tick"]<=o["tick"] and a["confirmed_ms"] is not None and a["confirmed_ms"]<=end]
    domain.sort(key=lambda a:a["tick"])
    ppm=c["drift_ppm"][source]+margin[source]
    span=bounds(o,domain,ppm)
    ready=o["available_ms"]
    proof=o["confirmed_ms"]
    consistent=True
    for i,a in enumerate(domain):
        prior=bounds(dict(tick=a["tick"],step_ms=o["step_ms"]),domain[:i],ppm)
        if prior and (prior[0]>a["reference_us"]+a["error_us"] or prior[1]<a["reference_us"]-a["error_us"]):
            consistent=False
    if not span:
        reason="no_anchor"
    elif not consistent or span[0]>span[1]:
        reason="conflict"
    elif span[0]<0 or span[1]>o["received_ms"]*1000:
        reason="invalid_time"
    elif span[1]<start*1000:
        reason="late_arrival"
    elif span[0]<start*1000 or span[1]>=end*1000:
        reason="boundary"
    elif o["value"] is None:
        reason="missing_value"
    elif ready is None or ready>end:
        reason="pending_ready"
    elif proof is None or proof>end:
        reason="pending_confirmation"
    elif not o["received_ms"]<=ready<=proof:
        reason="invalid_time"
    else:
        reason="included"
    row=dict(source=source,epoch=o["epoch"],seq=o["seq"],tick=o["tick"],ppm=ppm,
             received_ms=o["received_ms"],capture_us=span,anchors=domain,reason=reason)
    if ready is not None and ready<=end:
        row["available_ms"]=ready
    if proof is not None and proof<=end:
        row["confirmed_ms"]=proof
    if reason=="included":
        row.update(value=o["value"],unit=o["unit"])
    return row


def evaluate(data,margin):
    fields(margin,"light mass surface")
    for v in margin.values():
        number(v,0,50000)
    frames=[]
    width=data["width_ms"]
    for i in range(data["windows"]):
        start,end=i*width,(i+1)*width
        # A record becomes inspectable once, at the first decision after receipt.
        events=[assess(r,data["clocks"],margin,start,end) for r in data["rows"]
                if start<=r["received_ms"]<end]
        events.sort(key=lambda r:(r["source"],r["epoch"],r["seq"]))
        frames.append(dict(start_ms=start,decision_ms=end,events=events))
    # Only the envelope binds the whole recording. No future-file hashes in frames.
    return dict(schema=REVIEW,clock_sha256=data["clock_sha256"],extra_ppm=margin,
                confirmed=True,frames=frames)


def verify(folder,pin,receipt):
    data=inputs(folder,pin)
    expected=evaluate(data,decode(receipt)["extra_ppm"])
    check(pack(expected)==receipt,"approval or source differs")
    return b"".join(pack(dict(schema="kinet.desk-clock-window/1",decision_ms=f["decision_ms"],
        samples=[o for o in f["events"] if o["reason"]=="included"])) for f in expected["frames"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest="action",required=True)
    cmds.add_parser("demo").add_argument("folder",type=Path)
    for op in ("open","verify"):
        sub=cmds.add_parser(op)
        sub.add_argument("folder",type=Path)
        sub.add_argument("pin")
        if op=="verify":
            sub.add_argument("approval",type=Path)
        sub.add_argument("dest",type=Path)
    a=parser.parse_args()
    if a.action=="demo":
        files=demo()
        desk.write(a.folder,files)
        print(sha(files["clocks.json"]))
    elif a.action=="open":
        data=inputs(a.folder,a.pin)
        from tools.desk_clock_view import page
        desk.write(a.dest,{"review.html":page(data)})
    else:
        raw=read(a.approval.parent,a.approval.name,8*desk.LIMIT)
        result=verify(a.folder,a.pin,raw)
        desk.write(a.dest,{"features.jsonl":result,"approval.json":raw})
        print(sha(result))


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,RecursionError,OSError):
        sys.exit("Rejected. Check clock plan, sources, approval and new destination.")
