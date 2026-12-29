"""Kinet Desk offline workbench. Inputs remain read-only."""
import argparse
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import desk, desk_clock as clock
from tools.desk import check, decode, pack, read, sha

SCHEMA = "kinet.desk-ledger/1"
ACTIONS = ("hold","reject","anchor","reset")
MARGIN = dict.fromkeys(desk.UNITS,0)


def load(folder,pin):
    data = clock.inputs(folder,pin)
    # Interchange uses exact JS integers. No implicit conversions from JSON floats.
    check(all(r["received_ms"]<64000000 for r in data["rows"]))
    return data


def key(event):
    return event["source"]+"-"+str(event["epoch"])


def assess(frame, choices):
    groups = {key(e) for e in frame["events"]}
    check(type(choices) is dict and set(choices)==groups,"review every active domain")
    samples, rows = [], []
    for e in frame["events"]:
        action = choices[key(e)]
        check(action in ACTIONS,"unknown decision")
        if action in ("anchor","reset"):
            check(action==("reset" if e["epoch"] else "anchor"),"confirm the declared epoch")
            check(bool(e["anchors"]),"anchor unavailable")
        reason = e["reason"]
        if reason=="included":
            if action in ("hold","reject"):
                reason = action
            else:
                samples.append(e)
        rows.append(dict(source=e["source"],epoch=e["epoch"],seq=e["seq"],
                         action=action,gate=e["reason"],result=reason))
    feature = dict(schema="kinet.desk-feature/1",decision_ms=frame["decision_ms"],samples=samples)
    return feature,rows


def replay(data,actions):
    check(type(actions) is list and 0<len(actions)<=data["windows"],"invalid review length")
    frames = clock.evaluate(data,MARGIN)["frames"]
    ledger = dict(schema=SCHEMA,clock_sha256=data["clock_sha256"],steps=[])
    features, rows = [], []
    for frame,choices in zip(frames,actions):
        feature,events = assess(frame,choices)
        parent = sha(pack(ledger)) if features else None
        ledger["steps"].append(dict(parent=parent,choices=choices,decision_ms=frame["decision_ms"],
                                    frame_sha256=sha(pack(frame)),feature_sha256=sha(pack(feature))))
        features.append(pack(feature))
        rows.extend(events)
    return ledger,b"".join(features),rows


def verify(data,path):
    raw = read(path.parent,path.name)
    steps = decode(raw)["steps"]
    result = replay(data,[s["choices"] for s in steps])
    check(pack(result[0])==raw,"receipt differs from source or decisions")
    return result


def export(data,result):
    ledger,features,rows = result
    check(len(ledger["steps"])==data["windows"],"finish every window")
    evidence = {(o["source"],o["epoch"],o["seq"]):o for o in data["rows"]}
    for r in rows:
        o = evidence[r["source"],r["epoch"],r["seq"]]
        r.update(received_ms=o["received_ms"],available_ms=o["available_ms"],confirmed_ms=o["confirmed_ms"])
    report = dict(schema="kinet.desk-retrospective/1",clock_sha256=data["clock_sha256"],
                  receipt_sha256=sha(pack(ledger)),features_sha256=sha(features),rows=rows)
    return {"features.jsonl":features,"retrospective.json":pack(report)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["studio","demo","import","step","verify","export"])
    p.add_argument("source",type=Path)
    p.add_argument("pin",nargs="?")
    p.add_argument("--receipt",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--choices",help='JSON object keyed by source-epoch')
    p.add_argument("--open-browser",action="store_true",help="open the new local review in the default browser")
    a = p.parse_args(argv)
    if a.open_browser and a.command not in ("import","studio"):
        p.error("--open-browser requires import or studio")
    if a.command=="studio":
        check(not a.out and not a.pin and not a.receipt and not a.choices,"studio needs one fresh directory")
        a.source.mkdir()
        a.out = a.source
        a.source = a.out/"raw"
        files = clock.demo()
        desk.write(a.source,files)
        a.pin = sha(files["clocks.json"])
    if a.command=="demo":
        files = clock.demo()
        desk.write(a.source,files)
        print(sha(files["clocks.json"]))
        return
    data = load(a.source,a.pin)
    if a.command in ("import","studio"):
        from tools.desk_workbench_view import render,resource
        check(a.out,"new directory required")
        if a.command=="import":
            a.out.mkdir()
        payload = {"review.html":render(data),"validated.json":pack(data)}
        for name in ("desk_workbench.mjs","desk_projection.mjs"):
            payload[name] = resource(name)
        for name,raw in payload.items():
            with (a.out/name).open("xb") as f:
                f.write(raw)
        print("Desk · review.html · clocks.json SHA-256",a.pin)
        if a.open_browser:
            import webbrowser
            if not webbrowser.open((a.out/"review.html").resolve().as_uri()):
                print("Open review.html manually.")
        print("Imported",len(data["rows"]),"observations",data["windows"],"windows",sha(pack(data)))
        return
    result = verify(data,a.receipt) if a.receipt else None
    if a.command=="step":
        check(a.out and a.choices,"new receipt and choices required")
        actions = [s["choices"] for s in result[0]["steps"]] if result else []
        result = replay(data,actions+[decode(a.choices.encode())])
        with a.out.open("xb") as f:
            f.write(pack(result[0]))
    check(result,"receipt required")
    if a.command=="export":
        check(a.out,"new directory required")
        desk.write(a.out,export(data,result))
    print("Verified",len(result[0]["steps"]),"locked",sha(pack(result[0])))


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,TypeError,KeyError,IndexError,RecursionError) as exc:
        raise SystemExit("Refused. Check source version, evidence, choices and a fresh destination.") from exc
