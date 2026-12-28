"""Bounded SenML JSON measurement import (RFC 8428). No device or wall clock."""
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation, localcontext
import hashlib
import json
import re

from . import core
from .archive_store import require
from .workspace import decode

LIMIT = 1024 * 1024
MAX_RECORDS = 4096
MIN_TIME = (1 << 28) * core.NS
MAX_TIME = (1 << 63) - 1
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9:._/-]{0,127}")
FIELDS = {"bver", "bn", "bt", "bu", "bv", "n", "t", "u", "v"}
ZERO = Decimal(0)
UNITS = ("Cel", "%RH", "m/s2")


@dataclass(frozen=True)
class Reading:
    name: str
    unit: str
    capture_ns: int
    value: Decimal
    n: int | None = None
    received_ns: int | None = None
    visible_ns: int | None = None


@dataclass(frozen=True)
class Pack:
    source_sha256: str
    readings: tuple[Reading, ...]
    origin_ns: int | None = None
    predictor: str | None = None
    timing_sha256: str | None = None
    ignored: int = 0


def _text(raw):
    require(type(raw) is bytes and 0 < len(raw) <= LIMIT, "Expected 1 to 1048576 UTF-8 bytes")
    return raw.decode("utf-8")


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate SenML field")
    return result


def _decimal(token):
    require(len(token) <= 48, "Numeric token too long")
    x = Decimal(token)
    require(x.is_finite() and -24 <= x.as_tuple().exponent <= 18, "Unsupported numeric range")
    return x


def _number(x):
    require(type(x) is Decimal, "Expected numeric SenML field")
    return x


def _resolve(records):
    require(type(records) is list and 1 <= len(records) <= MAX_RECORDS,
            "Expected 1 to 4096 SenML records")
    bn = bu = ""
    bt = bv = ZERO
    units, seen, rows = {}, set(), []
    ignored = 0
    # Bound precision independently of the caller's active decimal context.
    with localcontext(Context(prec=112)):
        for i, obj in enumerate(records, 1):
            try:
                require(type(obj) is dict, "Expected a SenML object")
                extra = obj.keys() - FIELDS
                require(not any(k.endswith("_") for k in extra), "Unknown critical extension")
                require(not extra.intersection({"bs", "s", "vs", "vb", "vd", "ut", "vlo", "ct", "bct"}),
                        "Only numeric measurements supported")
                ignored += len(extra)
                require(_number(obj.get("bver", Decimal(10))) == 10, "Unsupported SenML version")
                bn, bu = obj.get("bn", bn), obj.get("bu", bu)
                bt, bv = _number(obj.get("bt", bt)), _number(obj.get("bv", bv))
                suffix = obj.get("n", "")
                require(type(bn) is str and type(suffix) is str and len(bn)+len(suffix) <= 128,
                        "Invalid sensor name")
                name = bn + suffix
                require(NAME.fullmatch(name), "Invalid resolved name")
                unit = obj.get("u", bu)
                require(bu in ("", *UNITS) and unit in UNITS,
                        "Expected Cel, %RH or m/s2")
                require(units.setdefault(name, unit) == unit, "Sensor changed units")
                ns = (bt + _number(obj.get("t", ZERO))) * core.NS
                require(MIN_TIME <= ns <= MAX_TIME and ns == ns.to_integral_value(),
                        "Need absolute POSIX time at whole nanoseconds")
                value = bv + _number(obj.get("v"))
                require(abs(value) <= 10**9, "Measurement out of range")
                if unit == "%RH":
                    require(0 <= value <= 100, "Humidity must be in [0, 100] %RH")
                require((name, ns) not in seen, "Duplicate sensor and capture time")
                seen.add((name, ns))
                rows.append(Reading(name, unit, int(ns), value))
            except ValueError as exc:
                raise ValueError(f"SenML record {i}: {exc}") from None
    return tuple(rows), ignored


def _stamp(x):
    require(type(x) is str and re.fullmatch("[1-9][0-9]{17,18}", x)
            and MIN_TIME <= int(x) <= MAX_TIME, "Expected POSIX ns as a decimal string")
    return int(x)


def _pin(actual, expected):
    require(type(expected) is str and re.fullmatch("[a-f0-9]{64}", expected)
            and actual == expected, "Timing file differs from saved SHA-256")


def loads(raw: bytes, *, timing: bytes | None = None,
          expected_timing_sha256: str | None = None) -> Pack:
    """Validate a complete finite pack before exposing any measurement."""
    try:
        records = json.loads(_text(raw), object_pairs_hook=_unique, parse_int=_decimal,
                             parse_float=_decimal, parse_constant=_decimal)
    except (InvalidOperation, RecursionError, ValueError):
        raise ValueError("Invalid SenML JSON, duplicate key or numeric token") from None
    rows, ignored = _resolve(records)
    digest = hashlib.sha256(raw).hexdigest()
    if timing is None:
        require(expected_timing_sha256 is None, "Missing pinned timing file")
        return Pack(digest, rows, ignored=ignored)
    text = _text(timing)
    timing_digest = hashlib.sha256(timing).hexdigest()
    if expected_timing_sha256 is not None:
        _pin(timing_digest, expected_timing_sha256)
    log = decode(text)
    core._fields(log, {"schema", "source_sha256", "predictor", "clock", "origin_ns", "records"},
                 "timing evidence")
    require(log["schema"] == "kinet.senml-timing/1" and log["source_sha256"] == digest
            and log["clock"] == "posix", "Wrong timing schema, source or clock")
    origin = _stamp(log["origin_ns"])
    predictor = core._identifier(log["predictor"], "predictor")
    require(type(log["records"]) is list and len(log["records"]) == len(rows),
            "Supply one timing entry per original record")
    timed, seen = [], set()
    for r, entry in zip(rows, log["records"], strict=True):
        require(type(entry) is list and len(entry) == 3, "Expected [n, received_ns, visible_ns]")
        n = core._integer(entry[0], "n", 0, 2**32-1)
        require((r.name, n) not in seen, "Duplicate sensor sequence")
        seen.add((r.name, n))
        received = _stamp(entry[1])
        visible = None if entry[2] is None else _stamp(entry[2])
        require(origin <= r.capture_ns <= received and (visible is None or received <= visible),
                "Inconsistent capture, receipt or visibility time")
        timed.append(Reading(r.name, r.unit, r.capture_ns, r.value, n, received, visible))
    return Pack(digest, tuple(timed), origin, predictor, timing_digest, ignored)


def export(pack):
    """Emit independent SenML objects in original order, without timing evidence."""
    return _encode_measurements(pack, pack.readings)


def _encode_measurements(pack, readings):
    require(not pack.ignored, "Cannot normalize a pack containing ignored extensions")
    require(readings, "No visible measurements in this window")
    out = []
    for r in readings:
        seconds, ns = divmod(r.capture_ns, core.NS)
        out.append(f'{{"n":"{r.name}","u":"{r.unit}","bt":{seconds},'
                   f'"t":0.{ns:09d},"v":{r.value:f}}}')
    data = ("[" + ",".join(out) + "]\n").encode("ascii")
    require(len(data) <= LIMIT, "Normalized output exceeds the import limit")
    return data


def _window(pack, as_of_ns, expected_timing_sha256, after_ns=None):
    require(pack.timing_sha256 is not None, "Predictor replay needs independent timing evidence")
    _pin(pack.timing_sha256, expected_timing_sha256)
    end = core._integer(as_of_ns, "as_of_ns", MIN_TIME, MAX_TIME)
    start = -1 if after_ns is None else core._integer(after_ns, "after_ns", MIN_TIME, end-1)
    return sorted((r for r in pack.readings if r.visible_ns is not None
                   and start < r.visible_ns <= end),
                  key=lambda r: (r.visible_ns, r.received_ns, r.name, r.n))


def window(pack, *, as_of_ns, expected_timing_sha256, after_ns=None):
    """Return a nonempty SenML pack of visible measurements in delivery order.

    Pin the evidence separately. Original capture times remain measurement
    times. Neither the full source digest nor the timing log leaves this API.
    """
    return _encode_measurements(pack, _window(pack, as_of_ns, expected_timing_sha256, after_ns))


def replay(pack, *, as_of_ns, expected_timing_sha256, after_ns=None):
    """Yield only visible scalar readings. Do not send whole-pack metadata downstream."""
    for r in _window(pack, as_of_ns, expected_timing_sha256, after_ns):
        yield dict(schema="kinet.senml-reading/1", predictor=pack.predictor, clock="posix",
                   name=r.name, unit=r.unit, value=format(r.value, "f"), n=r.n,
                   capture_ns=str(r.capture_ns), received_ns=str(r.received_ns),
                   predictor_visible_ns=str(r.visible_ns))


def imu(pack, *, x, y, frame, device, as_of_ns, expected_timing_sha256):
    """Project complete world-frame pairs at one cutoff for Kinet/1 inspection."""
    require(x != y and frame == "world_xy", "Specify distinct axes already in world_xy")
    pairs = {}
    for r in _window(pack, as_of_ns, expected_timing_sha256):
        if r.name in (x, y):
            require(r.unit == "m/s2", "IMU requires m/s2")
            pair = pairs.setdefault(r.n, {})
            pair[r.name] = r
    events = []
    for n, pair in sorted(pairs.items()):
        if len(pair) < 2:
            continue
        a, b = pair[x], pair[y]
        require((a.capture_ns, a.received_ns) == (b.capture_ns, b.received_ns),
                "Axis capture and receipt must agree")
        require(all(Decimal(str(float(r.value))) == r.value for r in (a, b)),
                "IMU value loses decimal precision in Kinet/1")
        events.append(dict(seq="S001", stream="imu", n=n, flags=[],
                           source_ns=a.capture_ns-pack.origin_ns,
                           received_ns=a.received_ns-pack.origin_ns,
                           values=dict(ax=float(a.value), ay=float(b.value))))
    require(events, "No complete visible IMU pairs")
    meta = dict(device=device, clock="posix-relative", origin_ns=0, drift_ppm=0,
                frame=frame, units=core.UNITS["imu"].copy())
    result = dict(schema=core.SCHEMA, source="import", streams={"imu": meta}, events=events)
    core.validate(result)
    return result
