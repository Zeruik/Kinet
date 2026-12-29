"""Offline two-source tabletop climate observations. No sensor I/O."""
import argparse
from collections import Counter
import csv
from decimal import Context, Decimal, localcontext
import hashlib
import io
import json
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.observation_view import page

COLUMNS = "group,source,seq,tick,unit,value,received_ms,available_ms,confirmed_ms"
PROFILE = "kinet.climate-map/1"
UNITS = {"temperature": ("Cel", "K"), "humidity": ("%RH", "fraction")}
OUTPUT = {"temperature": "Cel", "humidity": "%RH"}
SCALE = {"ms": 1, "s": 1000}
MAX = 10**12


def require(ok, msg="invalid mapping or input"):
    if not ok:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=True)+"\n").encode()


def label(s):
    require(isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", s))
    return s


def integer(x, low=0, high=MAX):
    require(type(x) is int and low <= x <= high)
    return x


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate mapping key")
    return obj


def mapping(raw):
    m = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    require(set(m) == set("schema reference groups sources decisions_ms max_age_ms max_skew_ms".split()))
    require(m["schema"] == PROFILE and m["reference"] == "elapsed_ms")
    g, d = m["groups"], m["decisions_ms"]
    require(type(g) is list and 1 <= len(g) <= 16 and len(set(map(label,g))) == len(g))
    require(type(d) is list and 1 <= len(d) <= 256 and sorted(set(map(integer,d))) == d)
    integer(m["max_age_ms"])
    integer(m["max_skew_ms"])
    require(type(m["sources"]) is dict and len(m["sources"]) == 2)
    for name, s in m["sources"].items():
        label(name)
        require(set(s) == set("kind clock tick_unit offset_ms error_ms unit".split()))
        label(s["clock"])
        require(s["tick_unit"] in SCALE and s["unit"] in UNITS[s["kind"]])
        integer(s["offset_ms"], -MAX)
        integer(s["error_ms"])
    require({s["kind"] for s in m["sources"].values()} == set(UNITS))
    require(len({s["clock"] for s in m["sources"].values()}) == 2)
    return m


def stamp(cell):
    if not re.fullmatch(r"0|[1-9]\d{0,12}", cell, re.ASCII) or int(cell) > MAX:
        raise ValueError("bad_timestamp")
    return int(cell)


def normalize(row, spec):
    if row["unit"] != spec["unit"]:
        raise ValueError("unit_mismatch")
    text = row["value"]
    if not text:
        raise ValueError("missing_value")
    if not re.fullmatch(r"-?[0-9]{1,6}(\.[0-9]{1,6})?", text):
        raise ValueError("bad_value")
    value = Decimal(text)
    if spec["unit"] == "K":
        value -= Decimal("273.15")
    if spec["unit"] == "fraction":
        value *= 100
    if (spec["kind"] == "humidity" and not 0 <= value <= 100) or (
            spec["kind"] == "temperature" and value < Decimal("-273.15")):
        raise ValueError("bad_value")
    return format(value.normalize(), "f") if value else "0"


def parse(raw, m):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    require(reader.fieldnames == COLUMNS.split(","), "unexpected CSV header")
    groups = {g: {s: [] for s in m["sources"]} for g in m["groups"]}
    seen, high, received = set(), {}, {}
    for i, row in enumerate(reader, 1):
        require(i <= 4096 and None not in row and None not in row.values(), "invalid row or size")
        group, name = row["group"], row["source"]
        require(group in groups and name in m["sources"], "undeclared group or source")
        spec = m["sources"][name]
        seq = stamp(row["seq"])
        key = (group, name)
        require((*key, seq) not in seen, "duplicate sequence")
        seen.add((*key, seq))
        item = dict(row=i, seq=seq)
        groups[group][name].append(item)
        try:
            tick = stamp(row["tick"])
            center = tick*SCALE[spec["tick_unit"]] + spec["offset_ms"]
            lo, hi = center-spec["error_ms"], center+spec["error_ms"]
            rx = stamp(row["received_ms"])
            if not 0 <= lo <= hi <= rx:
                raise ValueError("bad_timestamp")
            if rx < received.get(key, -1):
                raise ValueError("bad_timestamp")
            received[key] = rx
            if tick <= high.get(key, -1):
                raise ValueError("clock_regression")
            high[key] = tick
            item.update(tick=tick, capture_ms=[lo,hi], received_ms=rx)
            with localcontext(Context(prec=28)):
                value = normalize(row, spec)
            if not row["available_ms"]:
                raise ValueError("unknown_availability")
            ready = stamp(row["available_ms"])
            if not row["confirmed_ms"]:
                raise ValueError("unknown_confirmation")
            proof = stamp(row["confirmed_ms"])
            if not rx <= ready <= proof:
                raise ValueError("bad_timestamp")
            item.update(value=value, available_ms=ready, confirmed_ms=proof)
        except ValueError as exc:
            item["issue"] = str(exc)
    return groups


def select(rows, t, age):
    recent = [r for r in rows if "capture_ms" in r and r["capture_ms"][1] <= t
              and t-r["capture_ms"][0] <= age]
    for r in reversed(recent):
        if "issue" not in r and r["confirmed_ms"] <= t:
            return dict(state="ok", **r)
    if not recent:
        return dict(state="no_fresh_sample")
    last = recent[-1]
    return dict(state=last.get("issue") or ("not_ready" if last["available_ms"] > t else "late_confirmation"),
                row=last["row"], **{k:last[k] for k in ("capture_ms","received_ms","available_ms","confirmed_ms") if k in last})


def analyze(raw, config, *, data_sha256, map_sha256):
    """Return offline diagnostics separately from eligible feature rows."""
    require(len(raw) <= 1048576 and len(config) <= 65536)
    require(sha(raw) == data_sha256 and sha(config) == map_sha256, "wrong file digest")
    m = mapping(config)
    groups = parse(raw, m)
    report = dict(schema="kinet.climate-review/1", data_sha256=data_sha256, map_sha256=map_sha256,
                  mapping=m, units=OUTPUT, groups=[])
    features = []
    for g, streams in groups.items():
        issues, decisions = [], []
        for name, rows in streams.items():
            issues.extend(dict(source=name, seq=r["seq"], row=r["row"], issue=r["issue"])
                          for r in rows if "issue" in r)
        for t in m["decisions_ms"]:
            pair = {m["sources"][s]["kind"]: dict(source=s, **select(rows,t,m["max_age_ms"]))
                    for s, rows in streams.items()}
            result = dict(decision_ms=t, sources=pair, outcome="missing")
            decisions.append(result)
            if not all(r["state"] == "ok" for r in pair.values()):
                continue
            temp, humid = pair["temperature"], pair["humidity"]
            a,b = temp["capture_ms"]
            c,d = humid["capture_ms"]
            low, upper = max(0,a-d,c-b), max(b-c,d-a)
            result["skew_ms"] = [low,upper]
            if upper > m["max_skew_ms"]:
                result["outcome"] = "outside" if low > m["max_skew_ms"] else "uncertain"
                continue
            result["outcome"] = "matched"
            features.append(dict(group=g, decision_ms=t, temperature_Cel=temp["value"],
                                 humidity_pct=humid["value"]))
        report["groups"].append(dict(group=g, issues=issues, records={k:len(v) for k,v in streams.items()},
                                     counts=dict(Counter(r["outcome"] for r in decisions)), decisions=decisions))
    report["features_sha256"] = sha(b"".join(map(encode, features)))
    return report, features


def sample():
    config = dict(schema=PROFILE, reference="elapsed_ms", groups=["East","West","Spare"],
        decisions_ms=list(range(250,4000,500)), max_age_ms=800, max_skew_ms=520,
        sources={"Probe":dict(kind="temperature", clock="localA", tick_unit="ms", offset_ms=-990,
                              error_ms=5, unit="K"),
                 "Meter":dict(kind="humidity", clock="localB", tick_unit="s", offset_ms=-9980,
                              error_ms=10, unit="fraction")})
    rows = [COLUMNS]
    for g in config["groups"]:
        for i in range(8):
            t = i*500
            temp = str(Decimal("293.15")+Decimal(i)/10)
            if g == "East" and i == 2:
                temp = ""
            tick = 1000+t
            if g == "West" and i == 3:
                tick -= 600
            if g == "West" and i == 6:
                tick = "NaN"
            ready = "" if g == "West" and i == 4 else t+65
            unit = "Cel" if g == "West" and i == 7 else "K"
            rows.append(f"{g},Probe,{i},{tick},{unit},{temp},{t+35},{ready},{t+80}")
        if g == "Spare":
            continue
        for i in range(4):
            t = i*1000
            if g == "West" and i == 3:
                continue
            proof = t+150
            if g == "West" and i == 0:
                proof = ""
            if g == "East" and i == 2:
                proof = t+650
            rows.append(f"{g},Meter,{i},{10+i},fraction,0.4{i},{t+40},{t+120},{proof}")
    return ("\n".join(rows)+"\n").encode(), encode(config)


def bounded(path, limit):
    require(path.is_file() and not path.is_symlink())
    with path.open("rb") as f:
        return f.read(limit+1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest="op", required=True)
    commands.add_parser("demo").add_argument("out", type=Path)
    commands.add_parser("studio").add_argument("out", type=Path)
    parser = commands.add_parser("review")
    parser.add_argument("csv", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("data_sha256")
    parser.add_argument("map_sha256")
    parser.add_argument("out", type=Path)
    verify = commands.add_parser("verify")
    for name in ("csv", "mapping", "quality", "features"):
        verify.add_argument(name, type=Path)
    verify.add_argument("data_sha256")
    verify.add_argument("map_sha256")
    args = ap.parse_args()
    try:
        if args.op in ("studio", "demo"):
            raw, config = sample()
            args.out.mkdir()
            files = {"observations.csv":raw, "mapping.json":config}
            if args.op == "studio":
                report, _ = analyze(raw,config,data_sha256=sha(raw),map_sha256=sha(config))
                files["review.html"] = page(report)
        else:
            raw, config = bounded(args.csv,1048576), bounded(args.mapping,65536)
            report, features = analyze(raw,config,data_sha256=args.data_sha256,map_sha256=args.map_sha256)
            rows = b"".join(map(encode,features))
            if args.op == "verify":
                require(bounded(args.quality, 8388608) == encode(report))
                require(bounded(args.features, 1048576) == rows)
                print(json.dumps(dict(verified=len(features), features_sha256=sha(rows))))
                return
            files = {"features.jsonl":rows, "quality.json":encode(report),
                     "review.html":page(report)}
            args.out.mkdir()
        for name,data in files.items():
            with (args.out/name).open("xb") as f:
                f.write(data)
        print(json.dumps({k:sha(v) for k,v in files.items()}))
    except (KeyError, TypeError, ValueError, OSError, RecursionError, csv.Error):
        ap.error("check input, mapping, digests and fresh destination")


if __name__ == "__main__":
    main()
