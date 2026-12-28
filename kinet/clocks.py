"""Causal clock calibration for one run and one sequence, using integer ns."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from copy import deepcopy
from fractions import Fraction
from heapq import merge
from itertools import combinations

NS = 1_000_000_000
PPM = 1_000_000
TTL_NS = {"encoder": 60_000_000, "imu": 35_000_000, "vision": 180_000_000,
          "telemetry": 500_000_000}
SCENARIOS = ("clean", "none", "single", "outage", "outlier", "reset", "reorder", "reversal")
MAX_ANCHORS = 8
MAX_DOMAINS = 8
MAX_GAPS = 128
MAX_PENDING = 64
_MAX = 2**53 - 1
_COUNTER = 2**32 - 1
_HEADER = {"kind", "device", "clock", "epoch", "received_ns", "ordinal"}
_FIELDS = {
    "anchor": {"id", "source_ns", "reference_ns", "uncertainty_ns"},
    "event": {"stream", "n", "source_ns"},
    "tick": {"stream"},
    "close": {"stream"},
    "reset": set(),
}
_OPTIONAL = {"event": {"source_flags"}, "close": {"last_n", "recorder_drops"}}
_ISOLATE = {"anchor_conflict", "clock_reversal", "impossible_capture"}


def _int(value, name, lo=0, hi=_MAX):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{name} must be an integer in [{lo}, {hi}]")
    return value


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value):
        raise ValueError("Expected a 1-64 character ASCII identifier")


def _check(row: dict) -> None:
    if not isinstance(row, dict) or not isinstance(row.get("kind"), str):
        raise ValueError("Expected a clock record with a kind")
    kind = row["kind"]
    if kind not in _FIELDS:
        raise ValueError("Unknown clock record kind")
    keys = _HEADER | _FIELDS[kind]
    if not keys <= row.keys() <= keys | _OPTIONAL.get(kind, set()):
        raise ValueError(f"Missing or unexpected {kind} fields")
    _id(row["device"])
    _id(row["clock"])
    _int(row["epoch"], "epoch", hi=_COUNTER)
    _int(row["received_ns"], "received_ns")
    _int(row["ordinal"], "ordinal")
    if "stream" in row and (not isinstance(row["stream"], str) or row["stream"] not in TTL_NS):
        raise ValueError("Expected an encoder, imu, vision or telemetry stream")
    if kind == "anchor":
        _id(row["id"])
        _int(row["source_ns"], "source_ns")
        _int(row["reference_ns"], "reference_ns")
        _int(row["uncertainty_ns"], "uncertainty_ns", hi=NS)
    if kind == "event":
        _int(row["n"], "n", hi=_COUNTER)
        if row["source_ns"] is not None:
            _int(row["source_ns"], "source_ns")
        if row.get("source_flags", []) not in ([], ["invalid"], ["suspect"]):
            raise ValueError("Source flags must be empty, invalid or suspect")
    for field in ("last_n", "recorder_drops"):
        if row.get(field) is not None:
            _int(row[field], field, hi=_COUNTER)


class _Fit:
    """Intersect eight strips exactly. Only display metadata uses floats."""

    def __init__(self, anchors: list[dict], tolerance: int):
        self.pivot = anchors[0]["source_ns"]
        rows = sorted((a["source_ns"] - self.pivot,
                       max(0, a["reference_ns"] - a["uncertainty_ns"]),
                       min(a["received_ns"], a["reference_ns"] + a["uncertainty_ns"]))
                      for a in anchors)
        self.vertices = []
        if any(lo > hi for _, lo, hi in rows):
            return

        # For a fixed slope each strip bounds the intercept. Every pair must
        # overlap. Their lower/lower and upper/upper intersections are the only
        # interior slope breakpoints of the two piecewise-linear envelopes.
        amin, amax = Fraction(PPM, PPM + tolerance), Fraction(PPM, PPM - tolerance)
        breaks = set()
        for (s, low, high), (t, lower, upper) in combinations(rows, 2):
            if s == t:
                if lower > high or low > upper:
                    return
                continue
            amin = max(amin, Fraction(lower - high, t - s))
            amax = min(amax, Fraction(upper - low, t - s))
            if amin > amax:
                return
            breaks.update((Fraction(lower - low, t - s), Fraction(upper - high, t - s)))

        for a in {amin, amax} | {a for a in breaks if amin < a < amax}:
            n, d = a.numerator, a.denominator
            low = max(lo * d - s * n for s, lo, _ in rows)
            high = min(hi * d - s * n for s, _, hi in rows)
            self.vertices.append((n, d, low, high))
        self.count = len({s for s, _, _ in rows})
        self.span_ns = math.floor((rows[-1][0] - rows[0][0]) * amin)
        self.latest_ns = max(low for _, low, _ in rows)
        self.slopes = [[a.numerator, a.denominator] for a in (amin, amax)]
        self.drift = [float(PPM / a - PPM) for a in (amax, amin)]
        self.offsets = [b - self.pivot for b in self.bounds(self.pivot)]

    def bounds(self, source_ns: int) -> tuple[int, int]:
        delta = source_ns - self.pivot
        low = min((b + a * delta) // d for a, d, b, _ in self.vertices)
        high = max(-((-b - a * delta) // d) for a, d, _, b in self.vertices)
        return low, high

    def estimate(self, source_ns: int, received_ns: int) -> dict:
        low, high = self.bounds(source_ns)
        low = max(0, low)
        if low > received_ns or high < low or high > _MAX:
            return {"reason": "impossible_capture"}
        width = high - low
        age = received_ns - self.latest_ns
        reason = "qualified"
        if self.count < 3:
            reason = "insufficient_anchors"
        elif self.span_ns < NS:
            reason = "short_span"
        elif age > 2 * NS:
            reason = "stale_anchor"
        elif width > 2_000_000:
            reason = "wide_interval"
        return {
            "state": "qualified" if reason == "qualified" else "provisional",
            "reason": reason, "lo_ns": low, "hi_ns": high, "width_ns": width,
            "estimate_ns": (low + high) // 2, "anchor_age_ns": age, "span_ns": self.span_ns,
            "pivot_ns": self.pivot, "slope_range": deepcopy(self.slopes),
            "offset_range_ns": self.offsets.copy(), "drift_range_ppm": self.drift.copy(),
            "drift_ppm": sum(self.drift) / 2,
        }


def _domain(epoch: int) -> dict:
    return {"epoch": epoch, "revision": 0, "anchors": [], "isolation": None, "streams": {}}


def _stream() -> dict:
    return {"high": -1, "max_source": None, "gaps": [], "pending": [], "floor": -1,
            "pending_flags": [], "closed": False, "last_n": None, "recorder_drops": None}


def _counter(track: dict, n: int, source: int | None, flags: list) -> bool:
    """Account for half-open holes, including bounded checks on late counters."""
    high = track["high"]
    gaps = track["gaps"]
    low_time, high_time = track["max_source"], None
    if n > high:
        if n > high + 1:
            gaps.append([high + 1, n, low_time, source])
            flags.append("gap")
        track["high"] = n
    else:
        flags.append("late")
        for i, (lo, hi, before, after) in enumerate(gaps):
            if lo <= n < hi:
                low_time, high_time = before, after
                parts = []
                if lo < n:
                    parts.append([lo, n, before, after])
                if n + 1 < hi:
                    parts.append([n + 1, hi, before, after])
                gaps[i:i+1] = parts
                break
        else:
            raise ValueError("Duplicate counter in this clock epoch")
    if len(gaps) > MAX_GAPS:
        raise ValueError("Unresolved counter ranges exceed the clock buffer limit")
    if source is None:
        return True
    if (low_time is not None and source <= low_time or high_time is not None and source >= high_time):
        return False
    for gap in gaps:
        if gap[1] <= n and (gap[3] is None or source < gap[3]):
            gap[3] = source
        if gap[0] > n and (gap[2] is None or source > gap[2]):
            gap[2] = source
    if track["max_source"] is None or source > track["max_source"]:
        track["max_source"] = source
    return True


def _loss(track: dict) -> dict:
    holes = [[g[0], g[1]] for g in track["gaps"]]
    end = track["last_n"]
    if end is not None and end > track["high"]:
        holes.append([track["high"] + 1, end + 1])
    return {"holes": holes, "unresolved": sum(b - a for a, b in holes),
            "recorder_drops": track["recorder_drops"], "tail_unknown": end is None}


def _empty(domain: dict, reason: str) -> dict:
    return {
        "state": "unknown", "reason": reason, "flags": [],
        "revision": domain["revision"], "anchor_ids": [a["id"] for a in domain["anchors"]],
        "lo_ns": None, "hi_ns": None, "estimate_ns": None, "width_ns": None,
        "anchor_age_ns": None, "span_ns": None, "pivot_ns": None, "slope_range": None,
        "offset_range_ns": None, "drift_range_ppm": None, "drift_ppm": None,
    }


def _advance(track: dict, now: int, stream: str) -> dict | None:
    """Carry one winner and the as-yet unsafe candidates. Never rewind n."""
    # Even a newly expired packet blocks a late lower counter from replacing it.
    for packet in track["pending"]:
        if packet["hi_ns"] <= now:
            track["floor"] = max(track["floor"], packet["n"])
    track["pending"] = [p for p in track["pending"]
                        if p["n"] >= track["floor"] and now - p["lo_ns"] <= TTL_NS[stream]]
    winner = next((p for p in track["pending"] if p["n"] == track["floor"]), None)
    if len(track["pending"]) > MAX_PENDING:
        raise ValueError("Too many pending observations for a clock stream")
    return winner


def _isolate(domain: dict, out: dict, reason: str) -> None:
    domain["isolation"] = reason
    domain["streams"] = {
        key: {**track, "pending": []} for key, track in domain["streams"].items()
    }
    out["reason"] = reason
    out["flags"].append(reason)


class Calibrator:
    """Consume records in availability order. Use one instance per sequence."""

    def __init__(self, tolerance_ppm: int = 500):
        self.tolerance_ppm = _int(tolerance_ppm, "tolerance_ppm", 0, 10_000)
        self._domains = {}
        self._fits = {}
        self._cursor = None

    def push(self, record: dict) -> dict:
        _check(record)
        cursor = (record["received_ns"], record["ordinal"])
        if self._cursor is not None and cursor <= self._cursor:
            raise ValueError("Clock inputs must increase by (received_ns, ordinal)")
        key = record["device"], record["clock"]
        epoch, kind = record["epoch"], record["kind"]
        old = self._domains.get(key)
        if old is None and len(self._domains) >= MAX_DOMAINS:
            raise ValueError("Too many device clock domains in this sequence")
        row = deepcopy(record)
        if kind == "reset":
            if old is None or epoch != old["epoch"] + 1:
                raise ValueError("Reset must increment an existing clock epoch by one")
            domain, fit = _domain(epoch), None
            out = _empty(domain, "reset")
            out["flags"] = ["reset"]
            out["previous"] = {k: _loss(t) for k, t in old["streams"].items()}
        elif old is not None and epoch < old["epoch"]:
            out = _empty(_domain(epoch), "retired_epoch")
            out["flags"] = ["retired_epoch"]
            if kind == "tick":
                out.update(n=None, source_ns=None, packet_received_ns=None, packet_ordinal=None)
            self._cursor = cursor
            return {**row, **out}
        else:
            if epoch != (old["epoch"] if old else 0):
                raise ValueError("Start at epoch 0 and declare every reset")
            domain = _domain(0) if old is None else {**old, "streams": old["streams"].copy()}
            fit = self._fits.get(key)
            if kind == "anchor":
                out, fit = self._anchor(domain, row, fit)
            else:
                out = self._sample(domain, row, fit)
        self._domains[key], self._fits[key] = domain, fit
        self._cursor = cursor
        return {**row, **out}

    def _anchor(self, domain, row, fit):
        if domain["isolation"]:
            return _empty(domain, "isolated"), fit
        if any(a["id"] == row["id"] for a in domain["anchors"]):
            raise ValueError("Repeated synchronization anchor ID")
        domain["anchors"] = (domain["anchors"] + [row])[-MAX_ANCHORS:]
        domain["revision"] += 1
        fit = _Fit(domain["anchors"], self.tolerance_ppm)
        out = _empty(domain, "anchor_conflict")
        if not fit.vertices:
            _isolate(domain, out, "anchor_conflict")
        else:
            out.update(fit.estimate(row["source_ns"], row["received_ns"]))
        return out, fit

    @staticmethod
    def _sample(domain, row, fit):
        stream, now, kind = row["stream"], row["received_ns"], row["kind"]
        track = domain["streams"].get(stream, _stream()).copy()
        if track["closed"]:
            raise ValueError("Clock stream is closed until a new epoch")
        domain["streams"][stream] = track
        out = _empty(domain, "isolated" if domain["isolation"] else "no_anchor")
        if kind == "close":
            if row.get("last_n") is not None and row["last_n"] < track["high"]:
                raise ValueError("Declared final packet precedes an observed counter")
            track.update(closed=True, pending=[], last_n=row.get("last_n"),
                         recorder_drops=row.get("recorder_drops"))
            out.update(_loss(track), reason="closed")
        elif kind == "tick":
            previously_held = bool(track["pending"])
            winner = _advance(track, now, stream)
            out.update(n=None, source_ns=None, packet_received_ns=None, packet_ordinal=None)
            if winner is not None:
                out.update({k: deepcopy(winner[k]) for k in out if k not in
                            ("packet_received_ns", "packet_ordinal")})
                out.update(reason="eligible", packet_received_ns=winner["received_ns"],
                           packet_ordinal=winner["ordinal"])
            elif not domain["isolation"]:
                if track["pending"]:
                    out["reason"] = "waiting"
                else:
                    out["reason"] = "stale" if previously_held else "no_eligible_sample"
            out["flags"] = sorted(set(out["flags"]) | set(track["pending_flags"]))
            track["pending_flags"] = []
        else:
            track["gaps"] = [g.copy() for g in track["gaps"]]
            flags = out["flags"]
            flags.extend(row.get("source_flags", []))
            ordered = _counter(track, row["n"], row["source_ns"], flags)
            out["unresolved"] = sum(b - a for a, b, _, _ in track["gaps"])
            if domain["isolation"]:
                track["pending_flags"] = sorted(set(track["pending_flags"]) | set(flags))
                return out
            if not ordered:
                _isolate(domain, out, "clock_reversal")
            elif row["source_ns"] is None:
                out["reason"] = "missing_source"
                flags.append("missing_source")
            elif fit is not None:
                estimate = fit.estimate(row["source_ns"], now)
                if estimate["reason"] == "impossible_capture":
                    _isolate(domain, out, "impossible_capture")
                else:
                    out.update(estimate)
                    if out["state"] == "qualified" and not row.get("source_flags"):
                        packet = deepcopy({**row, **out})
                        packet["_evidence"] = domain["anchors"]
                        track["pending"] = track["pending"] + [packet]
                        _advance(track, now, stream)
            track["pending_flags"] = sorted(set(track["pending_flags"]) | set(flags))
        return out

    def snapshot(self, *, prefix_sha256: str | None = None) -> dict:
        """Take an independent checkpoint. Bind to a trusted archive prefix if known."""
        if prefix_sha256 is not None:
            _hash_field(prefix_sha256)
        state = {
            "schema": "kinet.clock-snapshot/1", "tolerance_ppm": self.tolerance_ppm,
            "prefix_sha256": prefix_sha256,
            "cursor": list(self._cursor) if self._cursor is not None else None,
            "domains": [{"device": device, "clock": clock, **deepcopy(domain)}
                        for (device, clock), domain in sorted(self._domains.items())],
        }
        return {**state, "sha256": _digest(state)}

    @classmethod
    def restore(cls, snapshot: dict, *, expected_prefix_sha256: str | None = None) -> Calibrator:
        """Validate and rebuild a local checkpoint. Its checksum cannot prove origin."""
        keys = {"schema", "tolerance_ppm", "prefix_sha256", "cursor", "domains", "sha256"}
        _require(type(snapshot) is dict and snapshot.keys() == keys)
        _require(snapshot["schema"] == "kinet.clock-snapshot/1")
        _hash_field(snapshot["sha256"])
        _require(snapshot["sha256"] == _digest({k: v for k, v in snapshot.items() if k != "sha256"}))
        if snapshot["prefix_sha256"] is not None:
            _hash_field(snapshot["prefix_sha256"])
        if expected_prefix_sha256 is not None:
            _hash_field(expected_prefix_sha256)
            if expected_prefix_sha256 != snapshot["prefix_sha256"]:
                raise ValueError("Clock checkpoint does not match archive prefix")
        instance = cls(snapshot["tolerance_ppm"])
        cursor, domains = snapshot["cursor"], snapshot["domains"]
        _require(type(domains) is list and len(domains) <= MAX_DOMAINS)
        if cursor is None:
            _require(not domains)
            return instance
        _require(type(cursor) is list and len(cursor) == 2 and bool(domains))
        instance._cursor = tuple(_int(value, "cursor") for value in cursor)
        for value in domains:
            _require(type(value) is dict and value.keys() == _domain(0).keys() | {"device", "clock"})
            domain = deepcopy(value)
            key = domain.pop("device"), domain.pop("clock")
            for identifier in key:
                _id(identifier)
            _require(key not in instance._domains)
            fit = _restore_domain(domain, key, instance._cursor, instance.tolerance_ppm)
            instance._domains[key], instance._fits[key] = domain, fit
        return instance


def _require(condition):
    if not condition:
        raise ValueError("Invalid or inconsistent clock checkpoint")


def _hash_field(value):
    _require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))


def _digest(body):
    try:
        text = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise ValueError("Clock checkpoint must be finite JSON") from None
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _evidence(anchors, key, epoch, revision, cursor, ppm):
    _require(type(anchors) is list and len(anchors) == min(revision, MAX_ANCHORS))
    prior = (-1, -1)
    ids = set()
    for row in anchors:
        _check(row)
        _require(row["kind"] == "anchor" and row["epoch"] == epoch)
        _require((row["device"], row["clock"]) == key and row["id"] not in ids)
        ids.add(row["id"])
        pos = row["received_ns"], row["ordinal"]
        _require(prior < pos <= cursor)
        prior = pos
    return _Fit(anchors, ppm) if anchors else None


def _restore_domain(domain, key, cursor, ppm):
    epoch = _int(domain["epoch"], "epoch", hi=_COUNTER)
    revision = _int(domain["revision"], "revision")
    isolation = domain["isolation"]
    _require(isolation is None or type(isolation) is str and isolation in _ISOLATE)
    fit = _evidence(domain["anchors"], key, epoch, revision, cursor, ppm)
    _require((fit is not None and not fit.vertices) == (isolation == "anchor_conflict"))
    streams = domain["streams"]
    _require(type(streams) is dict and streams.keys() <= TTL_NS.keys())
    for stream, track in streams.items():
        _require(type(track) is dict and track.keys() == _stream().keys())
        high = _int(track["high"], "high", -1, _COUNTER)
        floor = _int(track["floor"], "floor", -1, high)
        _require(type(track["closed"]) is bool)
        if track["max_source"] is not None:
            _int(track["max_source"], "max_source")
        for field in ("last_n", "recorder_drops"):
            if track[field] is not None:
                _require(track["closed"])
                _int(track[field], field, max(high, 0) if field == "last_n" else 0, _COUNTER)
        _require(type(track["gaps"]) is list and len(track["gaps"]) <= MAX_GAPS)
        prev = -1
        for gap in track["gaps"]:
            _require(type(gap) is list and len(gap) == 4)
            lo, hi, before, after = gap
            _int(lo, "gap start", prev + 1, high)
            _int(hi, "gap end", lo + 1, high)
            _require(not lo <= floor < hi)
            for value in (before, after):
                if value is not None:
                    _int(value, "gap bound")
            if before is not None and after is not None and isolation is None:
                _require(before < after)
            prev = hi
        flags = track["pending_flags"]
        valid_flags = _ISOLATE | {"gap", "late", "missing_source", "suspect", "invalid"}
        _require(type(flags) is list and len(flags) <= len(valid_flags))
        _require(all(type(f) is str and f in valid_flags for f in flags) and flags == sorted(set(flags)))
        pending = track["pending"]
        _require(type(pending) is list and len(pending) <= MAX_PENDING)
        if isolation or track["closed"]:
            _require(not pending)
        seen = set()
        for packet in pending:
            _require(type(packet) is dict)
            row = {k: v for k, v in packet.items() if k in _HEADER | _FIELDS["event"] | {"source_flags"}}
            _check(row)
            _require(row["kind"] == "event" and row["stream"] == stream and row["epoch"] == epoch)
            _require((row["device"], row["clock"]) == key and not row.get("source_flags"))
            _require(row["source_ns"] is not None and row["n"] not in seen and floor <= row["n"] <= high)
            _require(not any(lo <= row["n"] < hi for lo, hi, _, _ in track["gaps"]))
            seen.add(row["n"])
            pos = row["received_ns"], row["ordinal"]
            _require(pos <= cursor)
            rev = _int(packet.get("revision"), "packet revision", 1, revision)
            evidence = packet.get("_evidence")
            prior_fit = _evidence(evidence, key, epoch, rev, pos, ppm)
            _require(prior_fit and prior_fit.vertices)
            expected = _empty({"anchors": evidence, "revision": rev}, "")
            expected.update(prior_fit.estimate(row["source_ns"], row["received_ns"]))
            _require(expected["state"] == "qualified")
            flags = packet.get("flags")
            _require(flags in ([], ["gap"], ["late"]))
            expected.update(flags=flags, _evidence=evidence,
                            unresolved=_int(packet.get("unresolved"), "unresolved", hi=_COUNTER))
            _require(_digest({**row, **expected}) == _digest(packet))
    return fit


def from_recording(recording: dict, anchors: Iterable[dict], *, seq: str,
                   ticks: Iterable[int] = ()) -> Iterator[dict]:
    """Project one validated Kinet/1 sequence plus external sync evidence.

    For ties, emit packets before anchors and explicit ticks last. No fixed
    calibration or sensor values are copied into the clock estimator.
    """
    from . import core

    core.validate(recording)
    _id(seq)
    packets = [p for p in recording["events"] if p["seq"] == seq]
    if not packets:
        raise ValueError("Sequence not present in the recording")
    streams = {s: recording["streams"][s] for s in sorted({p["stream"] for p in packets})}
    keys = {(m["device"], m["clock"]) for m in streams.values()}

    def header(stream, kind, received_ns):
        meta = streams[stream]
        return {"device": meta["device"], "clock": meta["clock"], "epoch": 0,
                "kind": kind, "stream": stream, "received_ns": received_ns}

    def events():
        for packet in sorted(packets, key=core._arrival):
            yield {**header(packet["stream"], "event", packet["received_ns"]),
                   "source_ns": packet["source_ns"], "n": packet["n"],
                   "source_flags": packet["flags"].copy()}

    def sync():
        prior = (-1, -1)
        for anchor in anchors:
            _check(anchor)
            if (anchor["kind"] != "anchor" or anchor["epoch"] != 0
                    or (anchor["device"], anchor["clock"]) not in keys):
                raise ValueError("Expected epoch-zero anchors for an observed device clock")
            order = anchor["received_ns"], anchor["ordinal"]
            if order <= prior:
                raise ValueError("Order external anchors by receipt time and ordinal")
            prior = order
            yield anchor

    def grid():
        last = -1
        for t in ticks:
            last = _int(t, "tick", last + 1)
            for stream in streams:
                yield header(stream, "tick", t)

    ordered = merge(events(), sync(), grid(), key=lambda row: row["received_ns"])
    for ordinal, row in enumerate(ordered):
        yield {**row, "ordinal": ordinal}
    for stream in streams:
        ordinal += 1
        yield {**header(stream, "close", row["received_ns"]), "ordinal": ordinal}


def run(records: Iterable[dict], *, tolerance_ppm: int = 500) -> Iterator[dict]:
    """One frozen decision per source record, without sorting or looking ahead."""
    calibrator = Calibrator(tolerance_ppm)
    for record in records:
        yield calibrator.push(record)


def _trial(scenario: str, drift_ppm: int, seed: int) -> tuple[list[dict], dict[int, int]]:
    """Build truth separately. The calibrator only receives the first tuple item."""
    if scenario not in SCENARIOS:
        raise ValueError("Unknown clock scenario")
    _int(drift_ppm, "drift_ppm", -500, 500)
    rng = random.Random(_int(seed, "seed", -(2**63), 2**63 - 1))
    rows, epoch = [], 0

    def put(kind, received, truth=None, **fields):
        rows.append(({"kind": kind, "device": "sim.encoder", "clock": "sim.local",
                      "epoch": epoch, "received_ns": received, **fields}, truth))

    for i in range(241):
        t = i * 50_000_000
        if i == 120 and scenario in ("reset", "outlier", "reversal"):
            epoch = 1
            put("reset", t)
        n = i - epoch * 120
        source = 50_000_000 + n * 50_000_000 * (PPM + drift_ppm) // PPM
        if (i % 10 == 0 and scenario != "none" and (scenario != "single" or i == 0)
                and not (scenario == "outage" and 70 <= i < 160)):
            error = rng.randint(-100_000, 100_000)
            bad = scenario == "outlier" and i == 80
            put("anchor", t + (60_000_000 if bad else 2_000_000), id=f"A{i//10:02d}",
                source_ns=source, reference_ns=max(0, t + (50_000_000 if bad else error)),
                uncertainty_ns=100_000)
        if scenario == "reversal" and i == 80:
            source -= 100_000_000
        if scenario == "reorder" and i == 53:
            source = None
        if scenario != "reorder" or i not in (37, 81):
            late = scenario == "reorder" and i in (20, 71, 143)
            put("event", t + (120_000_000 if late else 3_000_000), t, stream="encoder",
                n=n, source_ns=source)
        put("tick", t + 10_000_000, stream="encoder")
    put("close", t + 11_000_000, stream="encoder", last_n=n,
        recorder_drops=int(scenario == "reorder"))
    records, truth = [], {}
    for ordinal, (row, target) in enumerate(sorted(rows, key=lambda x: x[0]["received_ns"])):
        records.append({**row, "ordinal": ordinal})
        if target is not None:
            truth[ordinal] = target
    return records, truth


def demo(scenario: str = "clean", drift_ppm: int = 250, seed: int = 42) -> list[dict]:
    """Return reproducible clock inputs without oracle timestamps."""
    return _trial(scenario, drift_ppm, seed)[0]


def _p95(series: list[int]) -> int | None:
    return sorted(series)[(95 * len(series) + 99) // 100 - 1] if series else None


def _score(events: list[tuple[dict, int, int | None]]) -> dict:
    good = [(e, t) for e, t, _ in events if e["state"] == "qualified"]
    errors = [abs(e["estimate_ns"] - t) for e, t in good]
    covered = sum(e["lo_ns"] <= t <= e["hi_ns"] for e, t in good)
    unknown = sum(e["state"] == "unknown" for e, _, _ in events)
    baseline = [error for _, _, error in events if error is not None]
    paired = [error for e, _, error in events if error is not None and e["state"] == "qualified"]
    return {
        "events": len(events), "qualified": len(good), "unknown": unknown,
        "provisional": len(events) - len(good) - unknown,
        "unknown_fraction": unknown / len(events),
        "withheld_fraction": (len(events) - len(good)) / len(events),
        "qualified_fraction": len(good) / len(events),
        "p95_abs_error_ns": _p95(errors), "max_abs_error_ns": max(errors, default=None),
        "p95_width_ns": _p95([e["width_ns"] for e, _ in good]),
        "covered": covered, "coverage": covered / len(good) if good else None,
        "offset_only_p95_ns": _p95(baseline), "paired_offset_only_p95_ns": _p95(paired),
    }


def _report(scenario: str, ppm: int, decisions: list[dict], truth: dict[int, int]) -> dict:
    events, anomalies = [], Counter()
    fault, recovery, offset = None, None, None
    ticks = eligible = 0
    for out in decisions:
        kind = out["kind"]
        if kind == "reset":
            offset = None
        if kind != "tick":
            anomalies.update(out["flags"])
            if fault is None and out["reason"] in _ISOLATE | {"reset", "stale_anchor"}:
                fault = out["received_ns"]
        if kind == "anchor":
            offset = out["reference_ns"] - out["source_ns"]
        elif kind == "event":
            t = truth[out["ordinal"]]
            err = (None if offset is None or out["source_ns"] is None
                   else abs(out["source_ns"] + offset - t))
            events.append((out, t, err))
            if fault is not None and recovery is None and out["state"] == "qualified":
                recovery = out["received_ns"]
        elif kind == "tick":
            ticks += 1
            eligible += int(out["n"] is not None)
        elif kind == "close":
            anomalies.update(unresolved=out["unresolved"], recorder_drops=out["recorder_drops"])
    return {
        "scenario": scenario, "drift_ppm": ppm, **_score(events),
        "after_2s": _score([item for item in events if item[1] >= 2 * NS]),
        "ticks": ticks, "eligible_ticks": eligible, "anomalies": dict(anomalies),
        "recovery": {"fault_ns": fault, "first_qualified_ns": recovery,
                     "delay_ns": recovery - fault if recovery is not None else None},
    }


def experiment(scenario: str = "clean", drift_ppm: int = 250, seed: int = 42) -> dict:
    """Evaluate only after calibration, keeping the simulation oracle separate."""
    records, truth = _trial(scenario, drift_ppm, seed)
    decisions = list(run(records))
    metrics = _report(scenario, drift_ppm, decisions, truth)
    return {"records": records, "decisions": decisions, "truth_ns": truth, "metrics": metrics}


def _case(scenario: str, ppm: int, seed: int) -> dict:
    return experiment(scenario, ppm, seed)["metrics"]


def benchmark(seed: int = 42) -> dict:
    """Deterministic synthetic accuracy and fault study. No wall-clock claims."""
    return {
        "schema": "kinet.clock-benchmark/1", "seed": seed, "tolerance_ppm": 500,
        "cases": [_case("clean", drift, seed) for drift in (-250, 0, 250)]
                 + [_case(name, 250, seed) for name in SCENARIOS[1:]],
    }
