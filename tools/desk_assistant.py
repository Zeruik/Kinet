"""Manual-first offline review of a separate synthetic validation pack."""
import argparse
from collections import Counter
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk_stress as frozen
from tools.desk import UNITS, pack, sha, check, decode, read

# The review actions are operator decisions. No hint can set a decision.
REASONS = {"hold":("uncertain","missing"),"keep":("queue","continuity"),"split":("anchor","restart")}


def fixture():
    runs, truth = [], []
    for k,src in enumerate(("light","surface","mass","light","mass","surface")):
        rows, actual = [], {}
        def ref(t,case=k):
            # +1000 ppm until 50 s to preserve the frozen prior, then change rate.
            return min(t,50000)*1001+(max(0,t-50000)*(999500+case*210))//1000

        for i in range(120):
            if i in (7+k,32+k,78+k) or (k==3 and i in (54,55,56)):
                continue
            t = i*1000+310+(i*37+k*53)%140
            shift = (0,240,0,95,210,0)[k] if i>=56 else 0
            delay = 34+(i*19+k)%21
            if k==0 and i in (51,53,55,57):
                delay+=1120
            if k in (2,5) and 56<=i<69:
                delay+=270
            us = ref(t)+shift*1000
            rx = us//1000+delay
            actual[rx] = us
            rows.append(dict(t=t,q=i+20,rx=rx,v=None if i==23 else
                             {"light":620,"mass":108,"surface":19300}[src]+i%9,
                             ready=rx+4,proof=None if i==67 else rx+9))
        # Last case is a faulty probe combined with a genuine queue.
        probe_us = ref(58700)+(0,240,0,95,210,235)[k]*1000
        probe = None if k==2 else dict(t=58700,us=probe_us,at=60001 if k==4 else probe_us//1000+14)
        runs.append(dict(source=src,unit=UNITS[src],rows=sorted(rows,key=lambda r:r["rx"]),probe=probe))
        truth.append(actual)
    return dict(schema="kinet.desk-assistant-source/1",runs=runs),truth


def review(data, choices, assisted=False):
    check(type(assisted) is bool and type(choices) is list and len(choices)==len(data["runs"]))
    reports = []
    for run,choice in zip(data["runs"],choices):
        check(type(choice) is str and choice.count("/")==1,"action/reason required")
        action,reason = choice.split("/")
        check(reason in REASONS.get(action,()),"unsupported reason")
        probe = run["probe"]
        visible = probe if probe and probe["at"]<=frozen.LOCK else None
        check(action!="split" or visible,"no timely probe")
        frames = frozen.project(run,action)
        reports.append(dict(choice=choice,probe=visible,locked=sha(pack(frames[:60])),
                            hint=frozen.detect(run) if assisted else None,frames=frames))
    return dict(schema="kinet.desk-assistant/1",source_sha256=sha(pack(data)),lock_ms=frozen.LOCK,
                policy="K44-8471eda",assisted=assisted,reports=reports)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["demo","save","verify"])
    p.add_argument("folder",type=Path)
    p.add_argument("file",type=Path,nargs="?")
    p.add_argument("--choices",nargs=6)
    p.add_argument("--assist",action="store_true")
    a = p.parse_args()
    data,_ = fixture()
    if a.command=="demo":
        from tools.desk_assistant_view import render
        page = render(data)
        a.folder.mkdir()
        (a.folder/"source.json").write_bytes(pack(data))
        (a.folder/"review.html").write_text(page,encoding="utf8")
        print("Source",sha(pack(data)))
        for i,r in enumerate(data["runs"],1):
            probe = r["probe"]
            print(i,r["source"],probe if probe and probe["at"]<=60000 else "unknown",
                  frozen.detect(r) if a.assist else "manual")
        return
    check(read(a.folder,"source.json")==pack(data),"unexpected source")
    check(a.file,"receipt required")
    if a.command=="save":
        result = review(data,a.choices,a.assist)
        with a.file.open("xb") as f:
            f.write(pack(result))
    else:
        raw = read(a.file.parent,a.file.name)
        saved = decode(raw)
        result = review(data,[r["choice"] for r in saved["reports"]],saved["assisted"])
        check(raw==pack(result),"receipt mismatch")
    for i,r in enumerate(result["reports"],1):
        print(i,r["choice"],dict(Counter(e[1] for f in r["frames"] for e in f)))


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,OSError,KeyError,RecursionError) as exc:
        raise SystemExit("Review refused. Check format, source, choices and destination.") from exc
