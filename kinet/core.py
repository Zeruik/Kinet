"""Kinet/1 recording, clock correction, causal alignment and playback."""

import base64
import binascii
import csv
import io
import itertools
import json
import math
import re
import time
from threading import Event
from collections.abc import Iterable, Iterator
from typing import Callable

SCHEMA = "kinet.recording/1"
NS = 1_000_000_000
MAX_TEXT_BYTES = 16 * 1024 * 1024
MAX_EVENTS = 40_000
MAX_SEQUENCES = 512
MAX_FRAMES = 80_000
MAX_DURATION_NS = 600 * NS
MAX_LATENCY_NS = 2 * NS
TTL_NS = {
    "encoder": 60_000_000,
    "imu": 35_000_000,
    "vision": 180_000_000,
    "telemetry": 500_000_000,
}
UNITS = {
    "encoder": {"x": "m", "y": "m", "vx": "m/s", "vy": "m/s"},
    "imu": {"ax": "m/s^2", "ay": "m/s^2"},
    "vision": {"cx": "m", "cy": "m"},
    "telemetry": {"battery": "%"},
}
FRAMES = {name: "world_xy" if name != "telemetry" else "base_link" for name in UNITS}
WIDTH, HEIGHT = 32, 24
_SAFE_INT = 2**53 - 1
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_PACKET = {"seq", "stream", "n", "source_ns", "received_ns", "flags", "values"}
_META = {"device", "clock", "origin_ns", "drift_ppm", "frame", "units"}
_FEATURES = tuple(key for units in UNITS.values() for key in units)


def _integer(value, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


def _identifier(value, name: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{name} must be a 1-64 character ASCII identifier")
    return value


def _fields(obj, keys, name: str):
    if not isinstance(obj, dict) or obj.keys() != keys:
        raise ValueError(f"Expected exactly {', '.join(sorted(keys))} in {name}")


def _tick(packet: dict, meta: dict) -> int:
    """Round (source - origin) / (1 + drift in ppm) to the nearest ns."""
    denominator = 1_000_000 + meta["drift_ppm"]
    delta = packet["source_ns"] - meta["origin_ns"]
    return (delta * 1_000_000 + denominator // 2) // denominator


def _check_metadata(streams: dict) -> None:
    if not isinstance(streams, dict) or not streams or not streams.keys() <= UNITS.keys():
        raise ValueError("Declare one or more supported streams")
    clocks = {}
    for stream, meta in streams.items():
        _fields(meta, _META, "stream metadata")
        _identifier(meta["device"], "device")
        clock = _identifier(meta["clock"], "clock")
        origin = _integer(meta["origin_ns"], "origin_ns", 0, _SAFE_INT)
        drift = _integer(meta["drift_ppm"], "drift_ppm", -10_000, 10_000)
        if clocks.setdefault(clock, (origin, drift)) != (origin, drift):
            raise ValueError("Conflicting calibration for the same clock domain")
        if meta["frame"] != FRAMES[stream] or meta["units"] != UNITS[stream]:
            raise ValueError(f"Check {stream} frame and units against the Kinet/1 profile")


def _check_values(stream: str, values: dict) -> None:
    keys = set(UNITS[stream])
    if stream == "vision" and isinstance(values, dict) and "gray8" in values:
        keys.add("gray8")
        image = values["gray8"]
        if not isinstance(image, str) or len(image) != WIDTH * HEIGHT * 4 // 3:
            raise ValueError("Expected a 32x24 Gray8 preview encoded in Base64")
        try:
            if len(base64.b64decode(image, validate=True)) != WIDTH * HEIGHT:
                raise ValueError
        except (ValueError, binascii.Error):
            raise ValueError("Malformed Gray8 Base64 preview") from None
    _fields(values, keys, f"{stream} values")
    for field in UNITS[stream]:
        number = values[field]
        if type(number) not in (int, float) or not -1e9 <= number <= 1e9:
            raise ValueError(f"Expected a finite {field} with magnitude <= 1e9")
        if field == "battery" and not 0 <= number <= 100:
            raise ValueError("Battery must be a percentage in [0, 100]")


def validate(recording: dict) -> None:
    """Check all packets, including clock order independent of input order."""
    _fields(recording, {"schema", "source", "streams", "events"}, "recording")
    if recording["schema"] != SCHEMA or recording["source"] not in ("synthetic", "import"):
        raise ValueError("Expected kinet.recording/1 with synthetic or import source")
    streams, packets = recording["streams"], recording["events"]
    _check_metadata(streams)
    if not isinstance(packets, list) or not 1 <= len(packets) <= MAX_EVENTS:
        raise ValueError(f"Expected 1 to {MAX_EVENTS} events")

    sequences = set()
    order = []
    for row, packet in enumerate(packets, 1):
        try:
            _fields(packet, _PACKET, "packet")
            seq = _identifier(packet["seq"], "seq")
            sequences.add(seq)
            if len(sequences) > MAX_SEQUENCES:
                raise ValueError(f"At most {MAX_SEQUENCES} sequences are supported")
            stream = packet["stream"]
            if not isinstance(stream, str) or stream not in streams:
                raise ValueError("Undeclared stream")
            n = _integer(packet["n"], "n", 0, 2**32 - 1)
            meta = streams[stream]
            _integer(packet["source_ns"], "source_ns", meta["origin_ns"], _SAFE_INT)
            t_ns = _tick(packet, meta)
            _integer(t_ns, "corrected capture time", 0, MAX_DURATION_NS)
            _integer(packet["received_ns"], "received_ns", t_ns, t_ns + MAX_LATENCY_NS)
            if packet["flags"] not in ([], ["suspect"], ["invalid"]):
                raise ValueError("Raw flags must be empty or contain suspect or invalid")
            _check_values(stream, packet["values"])
            order.append((seq, stream, n, t_ns))
        except ValueError as exc:
            raise ValueError(f"Packet {row}: {exc}") from None

    order.sort()
    for prev, curr in itertools.pairwise(order):
        if prev[:2] == curr[:2]:
            if prev[2] == curr[2]:
                raise ValueError("Duplicate packet number in the same sequence and stream")
            if prev[3] >= curr[3]:
                raise ValueError("Clock jump or duplicate capture time. Start a new sequence")


def _arrival(packet: dict) -> tuple:
    return packet["seq"], packet["received_ns"], packet["stream"], packet["n"]


def events(recording: dict) -> list[dict]:
    """Copy packets into corrected capture order, diagnosing loss at arrival."""
    validate(recording)
    out = []
    high = {}
    for packet in sorted(recording["events"], key=_arrival):
        stream = packet["stream"]
        meta = recording["streams"][stream]
        key = (packet["seq"], stream)
        previous = high.get(key, -1)
        n = packet["n"]
        flags = packet["flags"].copy()
        if n < previous:
            flags.append("late")
        elif n > previous + 1:
            flags.append("gap")
        high[key] = max(n, previous)
        out.append({
            **meta, **packet,
            "t_ns": _tick(packet, meta),
            "units": meta["units"].copy(),
            "values": packet["values"].copy(),
            "flags": flags,
        })
    out.sort(key=lambda p: (p["seq"], p["t_ns"], p["stream"], p["n"]))
    return out


def _frame(seq: str, t_ns: int, selected: dict, flags: set) -> dict:
    values = dict.fromkeys(_FEATURES)
    latest_n = dict.fromkeys(UNITS)
    ages_ns = dict.fromkeys(UNITS)
    gray8 = None
    for stream in UNITS:
        if stream not in selected:
            flags.add(f"missing:{stream}")
            continue
        sample = selected[stream]
        age = ages_ns[stream] = t_ns - sample["t_ns"]
        flags.update(f"{flag}:{stream}" for flag in sample["flags"])
        if age > TTL_NS[stream]:
            flags.add(f"stale:{stream}")
        if age > TTL_NS[stream] or "invalid" in sample["flags"]:
            continue
        for key in UNITS[stream]:
            values[key] = sample["values"][key]
        if stream == "vision":
            gray8 = sample["values"].get("gray8")
        latest_n[stream] = sample["n"]
    return {
        "seq": seq, "t_ns": t_ns, "values": values, "gray8": gray8,
        "flags": sorted(flags), "ages_ns": ages_ns, "latest_n": latest_n,
    }


class AlignmentLimit(ValueError):
    """The requested frame grid is too large, even for a valid recording."""


def _frame_count(end_ns: int, hz: int) -> int:
    """Grid ticks i starting at zero with floor(i * NS / hz) <= end_ns."""
    return ((end_ns + 1) * hz - 1) // NS + 1


def align(recording: dict, hz: int = 20) -> list[dict]:
    """Sample the latest *available* observations on a fixed causal grid."""
    _integer(hz, "hz", 1, 1000)
    packets = events(recording)
    ends = {p["seq"]: p["t_ns"] for p in packets}  # last in capture order
    counts = {seq: _frame_count(end, hz) for seq, end in ends.items()}
    if sum(counts.values()) > MAX_FRAMES:
        raise AlignmentLimit(f"Alignment exceeds {MAX_FRAMES} frames. Reduce rate or duration")
    packets.sort(key=_arrival)
    frames = []
    for seq, group in itertools.groupby(packets, key=lambda p: p["seq"]):
        selected = {}
        pending = next(group)
        for i in range(counts[seq]):
            t_ns = i * NS // hz
            flags = set()
            while pending is not None and pending["received_ns"] <= t_ns:
                stream = pending["stream"]
                for flag in ("gap", "late"):
                    if flag in pending["flags"]:
                        flags.add(f"{flag}:{stream}")
                if stream not in selected or pending["n"] > selected[stream]["n"]:
                    selected[stream] = pending
                pending = next(group, None)
            frames.append(_frame(seq, t_ns, selected, flags))
    return frames


def replay(
    events: Iterable[dict],
    speed: float = 1.0,
    *,
    clock: Callable = time.perf_counter,
    sleep: Callable = time.sleep,
    timeline: str = "capture",
    cancel: Event | None = None,
) -> Iterator[dict]:
    """Yield events on monotonic deadlines anchored to each sequence's start."""
    if type(speed) not in (int, float) or not (speed == 0 or 0.001 <= speed <= 1024):
        raise ValueError("Use speed 0 for immediate playback or a rate in [0.001, 1024]")
    if timeline not in ("capture", "received", "predictor"):
        raise ValueError("Unknown replay timeline")
    if cancel is not None and cancel.is_set():
        return
    seen = set()
    current = None
    for event in events:
        if cancel is not None and cancel.is_set():
            return
        if not isinstance(event, dict):
            raise ValueError("Expected a replay event")
        seq = _identifier(event.get("seq"), "seq")
        tick = _integer(event.get("t_ns"), "t_ns", 0, MAX_DURATION_NS)
        if timeline in ("received", "predictor"):
            tick = _integer(event.get("received_ns"), "received_ns", tick, tick + MAX_LATENCY_NS)
        if timeline == "predictor":
            tick = _integer(event.get("predictor_visible_ns"), "predictor_visible_ns", tick, _SAFE_INT)
        if current != seq:
            if seq in seen:
                raise ValueError("Replay requires one contiguous block per sequence")
            if len(seen) >= MAX_SEQUENCES:
                raise ValueError(f"At most {MAX_SEQUENCES} sequences are supported")
            seen.add(seq)
            current = seq
            start_tick = tick
            if speed:
                started = clock()
        elif tick < previous:
            raise ValueError(f"Replay events must be in {timeline} order")
        elif speed:
            delay = (tick - start_tick) / NS / speed - (clock() - started)
            if delay > 0:
                if cancel is None:
                    sleep(delay)
                elif cancel.wait(delay):
                    return
        previous = tick
        yield event
        if cancel is not None and cancel.is_set():
            return


def _check_size(text: str) -> None:
    if isinstance(text, str) and len(text) <= MAX_TEXT_BYTES:
        try:
            if text.isascii() or len(text.encode("utf-8")) <= MAX_TEXT_BYTES:
                return
        except UnicodeError:
            pass
    raise ValueError("Recording must be UTF-8 text up to 16 MiB")


def _unique(pairs: list[tuple]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON key")
        obj[key] = value
    return obj


_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", re.ASCII)


def _number(text: str):
    if len(text) > 32 or not _NUMBER.fullmatch(text):
        raise ValueError("Expected a JSON number of at most 32 characters")
    if "." not in text and "e" not in text.lower():
        return int(text)
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("Expected a finite decimal number")
    if number == 0 and re.search(r"[1-9]", text.lower().partition("e")[0]):
        raise ValueError("Decimal underflow. Use a representable sensor value")
    return number


def _json_in(text: str) -> dict:
    # The fixed schema allows two objects and one array per packet. Reject
    # pathological container counts before allocating Python objects.
    if (
        text.count("{") > MAX_EVENTS * 2 + 10
        or text.count("[") > MAX_EVENTS + 1
        or text.count(",") > MAX_EVENTS * 16 + 128
    ):
        raise ValueError("JSON exceeds the structural limits of a Kinet/1 recording")
    try:
        return json.loads(
            text, object_pairs_hook=_unique, parse_int=_number,
            parse_float=_number, parse_constant=_number,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON at line {exc.lineno}, column {exc.colno}") from None
    except RecursionError:
        raise ValueError("JSON nesting exceeds the recording schema") from None


_COLUMNS = (
    "schema", "source", "stream", "device", "clock", "origin_ns", "drift_ppm", "frame",
    "seq", "n", "source_ns", "received_ns", "flags", *_FEATURES, "gray8",
)


def _csv_out(recording: dict) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(_COLUMNS)
    streams = recording["streams"]

    def metadata(stream):
        m = streams[stream]
        return (
            SCHEMA, recording["source"], stream, m["device"], m["clock"],
            m["origin_ns"], m["drift_ppm"], m["frame"],
        )

    used = {p["stream"] for p in recording["events"]}
    for stream in sorted(streams.keys() - used):
        writer.writerow((*metadata(stream), *([""] * (len(_COLUMNS) - 8))))
    for packet in recording["events"]:
        values = packet["values"]
        writer.writerow((
            *metadata(packet["stream"]),
            packet["seq"], packet["n"], packet["source_ns"], packet["received_ns"],
            "".join(packet["flags"]), *(values.get(k, "") for k in _FEATURES),
            "b64:" + values["gray8"] if "gray8" in values else "",
        ))
    return output.getvalue()


def _csv_rows(text: str) -> Iterator[list[str]]:
    # Each physical line is one bounded record. No Kinet field needs a newline.
    source = io.StringIO(text, newline="")
    while line := source.readline(4097):
        if len(line) > 4096:
            raise ValueError("CSV rows may contain at most 4096 characters")
        try:
            row = next(csv.reader([line], strict=True))
        except csv.Error:
            raise ValueError("Malformed CSV quoting") from None
        if len(row) != len(_COLUMNS):
            raise ValueError(f"Expected {len(_COLUMNS)} columns in every CSV row")
        yield row


def _csv_in(text: str) -> dict:
    rows = _csv_rows(text)
    if next(rows, None) != list(_COLUMNS):
        raise ValueError("Expected the Kinet/1 CSV header. See docs/FORMAT.md")
    streams, packets, empty = {}, [], set()
    source = None
    for i, row in enumerate(rows, 2):
        fields = dict(zip(_COLUMNS, row))
        stream = fields["stream"]
        try:
            if fields["schema"] != SCHEMA or stream not in UNITS:
                raise ValueError("Unsupported schema or stream")
            if source is None:
                source = fields["source"]
            if fields["source"] != source:
                raise ValueError("Inconsistent source")
            meta = {
                "device": fields["device"], "clock": fields["clock"],
                "origin_ns": _number(fields["origin_ns"]), "drift_ppm": _number(fields["drift_ppm"]),
                "frame": fields["frame"], "units": UNITS[stream].copy(),
            }
            _check_metadata({stream: meta})
            if not any(row[8:]):
                if stream in streams:
                    raise ValueError("Repeated declaration of an empty stream")
                empty.add(stream)
                streams[stream] = meta
                continue
            if stream in empty or streams.setdefault(stream, meta) != meta:
                raise ValueError("Inconsistent stream metadata")
            if len(packets) >= MAX_EVENTS:
                raise ValueError(f"At most {MAX_EVENTS} packets are supported")
            values = {k: _number(fields[k]) for k in _FEATURES if fields[k]}
            if fields["gray8"]:
                if not fields["gray8"].startswith("b64:"):
                    raise ValueError("Prefix a CSV Gray8 preview with b64:")
                values["gray8"] = fields["gray8"][4:]
            packets.append({
                "seq": fields["seq"], "stream": stream,
                "n": _number(fields["n"]), "source_ns": _number(fields["source_ns"]),
                "received_ns": _number(fields["received_ns"]),
                "flags": [fields["flags"]] if fields["flags"] else [], "values": values,
            })
        except ValueError as exc:
            raise ValueError(f"CSV row {i}: {exc}") from None
    return {"schema": SCHEMA, "source": source, "streams": streams, "events": packets}


def loads(text: str, kind: str = "json") -> dict:
    """Read and validate a Kinet JSON or CSV recording in memory."""
    _check_size(text)
    text = text.removeprefix("\ufeff")
    if kind == "json":
        recording = _json_in(text)
    elif kind == "csv":
        recording = _csv_in(text)
    else:
        raise ValueError("Recording format must be json or csv")
    validate(recording)
    return recording


def dumps(recording: dict, kind: str = "json") -> str:
    """Emit deterministic compact JSON or fixed-column CSV with a final LF."""
    validate(recording)
    if kind == "json":
        text = json.dumps(recording, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    elif kind == "csv":
        text = _csv_out(recording)
    else:
        raise ValueError("Recording format must be json or csv")
    _check_size(text)
    return text
