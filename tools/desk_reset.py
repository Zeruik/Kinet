"""Offline reset review on a fixed, reproducible tabletop trace."""
import argparse
from collections import Counter
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import desk_clock as clock
from tools.desk import UNITS, pack, sha, read, decode, check

LOCK = 3000
ZERO = dict.fromkeys(UNITS, 0)
MODES = ("fixed", "manual", "review")


def sample():
    rows, truth = [], {}

    def add(src, seq, tick, rx, value, actual, proof=True):
        rows.append(dict(source=src, seq=seq, tick=tick, step_ms=1, received_ms=rx,
                         available_ms=rx+5, confirmed_ms=rx+10 if proof else None,
                         unit=UNITS[src], value=value))
        truth[rx] = actual

    for seq, tick, rx in [(0,200,215),(1,1100,1120),(3,2100,2120),(2,2050,2300),
                          (4,3200,3230),(5,4250,4280)]:
        add("light", seq, tick, rx, 420+seq, 1002*tick)
    for seq, tick, rx, offset in [(0,230,260,20000),(1,1430,1460,20000),
                                  (0,250,2260,2000000),(1,1250,3280,2000000),
                                  (2,2250,4290,2000000)]:
        add("mass", seq, tick, rx, 70+seq, offset+999*tick)
    for seq, tick, rx, value in [(0,400,420,22000),(1,1500,1520,None),(2,2600,2620,22010),
                                 (3,3100,3420,22100),(4,4100,4420,22110),(5,4300,4620,22120)]:
        add("surface", seq, tick, rx, value, tick*1000+(300000 if seq>=3 else 0), seq!=5)

    anchors = []
    def anchor(src, epoch, tick, ref, confirmed):
        anchors.append(dict(source=src, epoch=epoch, tick=tick, reference_us=ref,
                            error_us=100, confirmed_ms=confirmed))

    for src in UNITS:
        anchor(src, 0, 0, 20000 if src=="mass" else 0, 25)
    for t in range(1000,5000,1000):
        anchor("light", 0, t, 1002*t, t+15)
    anchor("mass", 1, 0, 2000000, 3001)
    anchor("surface", 1, 3100, 3400000, 3430)
    return dict(schema="kinet.desk-reset-demo/1", width_ms=1000, windows=6,
                rows=sorted(rows,key=lambda r:r["received_ms"]),
                clocks=dict(anchors=anchors,drift_ppm=dict(light=2000,mass=1000,surface=1000))), truth


def propose(rows, cutoff):
    previous, hints = {}, {}
    for r in rows:
        src, rx = r["source"], r["received_ms"]
        if rx >= cutoff:
            continue
        prior = previous.get(src)
        if prior and prior["tick"]>r["tick"] and prior["seq"]>r["seq"]:
            drop = prior["tick"]-r["tick"]
            check(src not in hints,"multiple resets outside demo scope")
            hints[src] = dict(rx=rx, prior=prior["received_ms"], drop_ms=drop,
                              grade="strong" if drop>=500 else "weak")
        previous[src] = r
    return hints


def replay(data, mode, choices):
    hints = propose(data["rows"], LOCK)
    clocks = data["clocks"]
    if mode=="fixed":
        clocks = dict(drift_ppm=ZERO, anchors=[dict(a,error_us=5000) for a in clocks["anchors"]
                                              if a["epoch"]==a["tick"]==0])
    frames = []
    for i in range(data["windows"]):
        start, end = i*1000, (i+1)*1000
        events = []
        for r in data["rows"]:
            src, rx = r["source"], r["received_ms"]
            if not start<=rx<end:
                continue
            epoch = 0
            if mode=="manual":
                # Independently supplied operator marks in this comparator only.
                epoch = int(rx >= {"mass":2260,"surface":3420}.get(src,9999))
            elif mode=="review" and src in hints and rx>=hints[src]["rx"]:
                action = "pending" if end<=LOCK else choices[src]
                if action=="pending":
                    events.append(dict(source=src,received_ms=rx,reason="pending_review"))
                    continue
                epoch = int(action=="confirm")
            events.append(clock.assess(dict(r,epoch=epoch),clocks,ZERO,start,end))
        frames.append(dict(start_ms=start,decision_ms=end,events=events))
    return frames


def receipt(data, choices):
    hints = propose(data["rows"], LOCK)
    check(set(choices)==set(hints) and all(v in ("confirm","reject") for v in choices.values()))
    frames = replay(data,"review",choices)
    return dict(schema="kinet.desk-reset-review/1",source_sha256=sha(pack(data)),
                lock_ms=LOCK,locked_sha256=sha(pack(frames[:3])),hints=hints,choices=choices,frames=frames)


def compare(data,truth,choices):
    runs = {m:replay(data,m,choices) for m in MODES}
    errors, report = {}, {}
    for m, frames in runs.items():
        events = [e for f in frames for e in f["events"]]
        accepted = {e["received_ms"]:e["capture_us"] for e in events if e["reason"]=="included"}
        errors[m] = {k:abs(sum(v)//2-truth[k]) for k,v in accepted.items()}
        report[m] = dict(reasons=dict(Counter(e["reason"] for e in events)),
                         outside=sum(not lo<=truth[k]<=hi for k,(lo,hi) in accepted.items()),
                         mae_us=round(sum(errors[m].values())/len(accepted),2))
    common = set.intersection(*(set(e) for e in errors.values()))
    for m in runs:
        report[m].update(common=len(common),paired_us=round(sum(errors[m][k] for k in common)/len(common),2))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["demo","save","verify"])
    p.add_argument("directory",type=Path)
    p.add_argument("receipt",type=Path,nargs="?")
    for src in ("light","mass"):
        p.add_argument("--"+src,choices=["confirm","reject"])
    a = p.parse_args()
    data, truth = sample()
    if a.command=="demo":
        from tools.desk_reset_view import render
        a.directory.mkdir()
        (a.directory/"source.json").write_bytes(pack(data))
        (a.directory/"review.html").write_text(render(data,truth),encoding="utf8")
        print("Reset proposals",propose(data["rows"],LOCK))
        return
    check(read(a.directory,"source.json")==pack(data),"unexpected fixture")
    check(a.receipt is not None,"receipt required")
    if a.command=="save":
        choices = dict(light=a.light,mass=a.mass)
        encoded = pack(receipt(data,choices))
        with a.receipt.open("xb") as out:
            out.write(encoded)
    else:
        raw = read(a.receipt.parent,a.receipt.name)
        choices = decode(raw)["choices"]
        check(raw==pack(receipt(data,choices)),"review mismatch")
    print("Reset comparison",compare(data,truth,choices))


if __name__=="__main__":
    main()
