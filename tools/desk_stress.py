"""K44 offline tabletop segmentation exercise. Only the pinned synthetic pack is accepted."""
import argparse
from collections import Counter
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.desk import UNITS, pack, sha, check, decode, read

LOCK = 60000
LIMIT = 150000
POLICY = "kinet.desk-stress/1"
# Name and labels stay in evaluation, never in clock observations.
CASES = ("reorder", "queue", "hidden", "counter", "blind", "blind_queue",
         "small", "drift", "late", "gap")


def sample(name):
    source = {"reorder":"light","drift":"light","counter":"mass","gap":"mass"}.get(name,"surface")
    shift = dict(hidden=300, blind=300, small=70, late=300, gap=300).get(name,0)
    zero = 57000 if name=="counter" else 0
    known = name not in ("blind","blind_queue")
    truth, rows = {}, []
    for i in range(120):
        if 25<=i<30 or name=="gap" and 57<=i<60:
            continue
        after = i>=57
        tick = i*1000+200-(zero if after else 0)
        actual = (i*1000+200)*1001+(shift*1000 if after else 0)
        delay = 300 if after and name in ("queue","blind_queue") else 0
        if name=="reorder" and 52<=i<60 and i%2==0:
            delay = 1100
        rx = actual//1000+20+delay
        truth[rx] = actual
        rows.append(dict(t=tick,q=i-(57 if after and zero else 0),rx=rx,
                         v=None if i==14 else {"light":400,"mass":75,"surface":21000}[source]+i%4,
                         ready=rx+3,proof=None if i==18 else (i+1)*1000+1 if i==35 else rx+5))
    ref = 58000*1001+shift*1000
    confirm = 60001 if name=="late" else ref//1000+10 if known else None
    return dict(source=source,unit=UNITS[source],rows=sorted(rows,key=lambda x:x["rx"]),
                probe=dict(t=58000-zero,us=ref,at=confirm) if known else None),truth


def dataset():
    return dict(schema="kinet.desk-stress-source/1",runs=[sample(n)[0] for n in CASES])


def interval(t, origin, us):
    delta = t-origin
    return [us+999*delta-100,us+1001*delta+100]


def prior(t):
    return interval(t,50000,50050000) if t>=50000 else interval(t,0,0)


def detect(run):
    prev = None
    count = longest = drops = 0
    for r in run["rows"]:
        if r["rx"]>=LOCK:
            break
        if prev and r["q"]<prev["q"] and r["t"]<prev["t"]:
            drops += 1
        count = count+1 if r["rx"]*1000-prior(r["t"])[1]>LIMIT else 0
        longest = max(count,longest)
        prev = r
    a = run["probe"]
    gap = None
    if a and a["at"]<=LOCK:
        lo,hi = prior(a["t"])
        gap = max(0,lo-a["us"]-100,a["us"]-100-hi)
    alert = bool(drops or longest)
    if not alert:
        state = "conflict" if gap else "quiet"
    elif gap is None:
        state = "unknown"
    elif longest>=2 and gap>LIMIT:
        state = "candidate"
    else:
        state = "unconfirmed"
    return dict(drops=drops,streak=longest,gap_us=gap,alert=alert,state=state)


def project(run, action):
    # Decisions are made once in receipt bins. No projection from the future probe.
    frames = [[] for _ in range(120)]
    for r in run["rows"]:
        t,rx = r["t"],r["rx"]
        i = rx//1000
        end = (i+1)*1000
        a = run["probe"]
        lo,hi = prior(t)
        reason = None
        if end<=LOCK:
            if rx*1000-hi>LIMIT:
                reason = "suspect"
        elif action=="hold":
            reason = "held"
        elif action=="split":
            if not a or a["at"]>end or a["t"]>t:
                reason = "no_anchor"
            else:
                lo,hi = interval(t,a["t"],a["us"])
        if action=="fixed":
            lo,hi = t*1000-5000,t*1000+5000
        if not reason:
            if hi>rx*1000 or lo<i*1000000 or hi>=end*1000:
                reason = "outside_bin"
            elif r["v"] is None:
                reason = "missing"
            elif r["ready"]>end or r["proof"] is None or not rx<=r["ready"]<=r["proof"]<=end:
                reason = "pending"
        frames[i].append([rx,reason] if reason else [rx,"ok",lo,hi,r["v"]])
    return frames


def receipt(data, choices):
    reports = []
    check(type(choices) is list and len(choices)==len(data["runs"]))
    for run,action in zip(data["runs"],choices):
        hint = detect(run)
        allowed = {"candidate":("hold","keep","split"),"unknown":("hold","keep"),"conflict":("hold","keep")}
        check(action in allowed.get(hint["state"],("keep",)),"invalid decision")
        frames = project(run,action)
        reports.append(dict(hint=hint,action=action,locked=sha(pack(frames[:60])),frames=frames))
    return dict(schema=POLICY,lock_ms=LOCK,threshold_us=LIMIT,source_sha256=sha(pack(data)),reports=reports)


def compare(data):
    # Counterfactual policies only. Simulate accepting every suggestion for stress testing.
    errors = {m:{} for m in ("fixed","manual","single","corroborated")}
    reasons = {m:Counter() for m in errors}
    misses = Counter()
    alarms = {m:Counter() for m in ("single","corroborated")}
    for i,(name,run) in enumerate(zip(CASES,data["runs"])):
        truth = sample(name)[1]
        hint = detect(run)
        reset = name in ("hidden","counter","blind","small","late","gap")
        for m,flag in [("single",hint["alert"]),("corroborated",hint["state"]=="candidate")]:
            alarms[m][("TP" if reset else "FP") if flag else ("FN" if reset else "TN")]+=1
        actions = dict(fixed="fixed",manual="split" if reset else "keep",
                       single="split" if hint["alert"] else "keep",
                       corroborated={"candidate":"split","unknown":"hold","conflict":"hold"}.get(hint["state"],"keep"))
        for m,action in actions.items():
            for frame in project(run,action):
                for rx,reason,*rest in frame:
                    reasons[m][reason]+=1
                    if reason=="ok":
                        lo,hi,_ = rest
                        errors[m][i,rx] = abs((lo+hi)//2-truth[rx])
                        misses[m] += int(not lo<=truth[rx]<=hi)
    common = set.intersection(*(set(e) for e in errors.values()))
    return {m:dict(reasons=dict(reasons[m]),outside=misses[m],alarms=dict(alarms.get(m,{})),
                   mae_us=round(sum(e.values())/len(e),2),common=len(common),
                   paired_us=round(sum(e[k] for k in common)/len(common),2)) for m,e in errors.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cmd",choices=["demo","save","verify"])
    p.add_argument("folder",type=Path)
    p.add_argument("file",type=Path,nargs="?")
    p.add_argument("--actions",nargs="+")
    args = p.parse_args()
    data = dataset()
    if args.cmd=="demo":
        from tools.desk_stress_view import render
        args.folder.mkdir()
        (args.folder/"source.json").write_bytes(pack(data))
        (args.folder/"review.html").write_text(render(data),encoding="utf8")
        print(sha(pack(data)),compare(data))
        for i,r in enumerate(data["runs"],1):
            print(i,r["source"],detect(r))
        return
    check(read(args.folder,"source.json")==pack(data),"unexpected source")
    check(args.file,"receipt required")
    if args.cmd=="save":
        result = receipt(data,args.actions)
        with args.file.open("xb") as f:
            f.write(pack(result))
    else:
        raw = read(args.file.parent,args.file.name)
        result = receipt(data,[r["action"] for r in decode(raw)["reports"]])
        check(pack(result)==raw,"invalid receipt")
    for i,r in enumerate(result["reports"],1):
        print(i,r["action"],dict(Counter(e[1] for f in r["frames"] for e in f)))


if __name__=="__main__":
    main()
