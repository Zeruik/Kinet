"""Causal windows over a compact, checksummed projection of aligned captures."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator

from . import __version__

SCHEMA = "kinet.dataset/1"
GROUP_SCHEMA = "kinet.dataset/2"
PRODUCERS = ("0.1.0", "0.2.0", "0.2.1", "0.2.2", "0.2.3", "0.3.0", "0.4.0", "0.5.0", "0.6.0", "0.7.0", "0.8.0", "0.9.0", __version__)
HZ = 20
STEP_NS = 1_000_000_000 // HZ
WINDOW = 5
HORIZON = 4
HORIZON_MS = STEP_NS * HORIZON // 1_000_000
SECONDS = HORIZON_MS / 1000
# Frozen input contract. Changes to core freshness policy require revalidation.
MAX_AGE_NS = {"encoder": 60_000_000, "imu": 35_000_000, "vision": 180_000_000}
_CHANNELS = {"encoder": ("x", "y", "vx", "vy"), "imu": ("ax", "ay"), "vision": ("cx", "cy")}
_FLAGS = {"missing", "stale", "invalid", "gap", "late", "suspect"}
_MAX_FRAMES = 80_000
_MAX_SEQUENCES = 512
FEATURES = [
    f"{axis}.{name}"
    for axis in ("x", "y")
    for name in ("velocity", "accel", "dv", "mean_accel", "vision_shift",
                 "vision_residual", "velocity_age")
]


def _digest(value: object) -> str:
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("Expected finite, acyclic JSON data") from None
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _seal(schema: str, **fields) -> dict:
    body = {"schema": schema, "version": __version__, **fields}
    return {**body, "sha256": _digest(body)}


def _is_hash(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def _check(artifact: dict, schema: str, keys: set[str]) -> None:
    if (not isinstance(artifact, dict)
            or set(artifact) != keys | {"schema", "version", "sha256"}
            or artifact["schema"] != schema or artifact["version"] not in PRODUCERS):
        raise ValueError(f"Expected {schema} from a supported version with exact fields")
    if not _is_hash(artifact["sha256"]) or artifact["sha256"] != _digest(
            {k: v for k, v in artifact.items() if k != "sha256"}):
        raise ValueError(f"Invalid {schema} checksum")


def _check_timing(obj: dict) -> None:
    for key, value in (("hz", HZ), ("window", WINDOW), ("horizon_ms", HORIZON_MS)):
        if type(obj[key]) is not int or obj[key] != value:
            raise ValueError("Expected 5 input ticks at 20 Hz and a 200 ms target")


def _real(value, bound: float = 1e30) -> bool:
    return type(value) in (int, float) and abs(value) <= bound and math.isfinite(value)


def _is_seq(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value))


def _project(frame: dict) -> dict:
    """Keep only the data the predictor consumes. A null channel marks a gap."""
    if not isinstance(frame, dict) or not _is_seq(frame.get("seq")):
        raise ValueError("Expected an aligned frame with a valid sequence ID")
    t = frame.get("t_ns")
    if type(t) is not int or not 0 <= t < 2**63:
        raise ValueError("Expected nonnegative integer frame time in nanoseconds")
    values, ages, flags = frame.get("values"), frame.get("ages_ns"), frame.get("flags")
    if not isinstance(values, dict) or not isinstance(ages, dict) or not isinstance(flags, list):
        raise ValueError("Expected values, ages_ns and flags on each aligned frame")
    if len(flags) > len(_FLAGS) * (len(_CHANNELS) + 1):
        raise ValueError("Too many frame quality flags")
    kept = []
    for flag in flags:
        if not isinstance(flag, str) or ":" not in flag:
            raise ValueError("Invalid quality flag")
        status, stream = flag.split(":", 1)
        if status not in _FLAGS or stream not in (*_CHANNELS, "telemetry"):
            raise ValueError("Unsupported quality flag")
        if stream != "telemetry":
            if flag in kept:
                raise ValueError("Duplicate frame quality flag")
            kept.append(flag)
    compact, times = {}, {}
    for stream, names in _CHANNELS.items():
        if stream not in ages or not all(name in values for name in names):
            raise ValueError(f"Missing {stream} fields, use null for absent observations")
        age = ages[stream]
        if age is not None and (type(age) is not int or not 0 <= age <= t):
            raise ValueError(f"Invalid {stream} age or observation outside the causal interval")
        times[stream] = age
        for name in names:
            value = values[name]
            if value is not None and not _real(value, 1e6):
                raise ValueError(f"Expected {name} to be null or a bounded finite number")
            compact[name] = float(value) if value is not None else None
    return {"seq": frame["seq"], "t_ns": t, "values": compact, "ages_ns": times, "flags": kept}


def _check_step(previous: dict, current: dict) -> None:
    diff = current["t_ns"] - previous["t_ns"]
    if diff <= 0 or diff % STEP_NS:
        raise ValueError("Time jump, duplicate tick or incompatible 20 Hz alignment")
    for stream in _CHANNELS:
        before, after = previous["ages_ns"][stream], current["ages_ns"][stream]
        if before is not None and after is not None and after > before + diff:
            raise ValueError(f"Observation time jumped backwards for {stream}")


def _usable(frame: dict, channels=_CHANNELS) -> bool:
    for stream, keys in channels.items():
        age = frame["ages_ns"][stream]
        if age is None or age > MAX_AGE_NS[stream]:
            return False
        if any(frame["values"][key] is None for key in keys):
            return False
    for flag in frame["flags"]:
        status, stream = flag.split(":", 1)
        if stream in channels and status != "late":
            return False
    return True


def checked_window(window: list[dict]) -> list[dict]:
    """Validate raw or compact frame input for an offline prediction."""
    if not isinstance(window, list) or len(window) != WINDOW:
        raise ValueError(f"Prediction needs exactly {WINDOW} aligned frames")
    frames = [_project(frame) for frame in window]
    first = frames[0]
    for i, frame in enumerate(frames):
        if frame["seq"] != first["seq"] or frame["t_ns"] != first["t_ns"] + i * STEP_NS:
            raise ValueError("Prediction needs a single sequence with consecutive 20 Hz ticks")
        if i:
            _check_step(frames[i - 1], frame)
        if not _usable(frame):
            raise ValueError("Prediction needs fresh, reliable encoder, IMU and vision inputs")
    return frames


def _features(frames: list[dict]) -> list[float]:
    """Map a checked historical window to the v1 feature order."""
    first, last = frames[0]["values"], frames[-1]["values"]
    ages = frames[-1]["ages_ns"]
    lag = (ages["vision"] - ages["encoder"]) * 1e-9
    out = []
    for axis in ("x", "y"):
        v, a, c = "v" + axis, "a" + axis, "c" + axis
        out.extend((
            last[v],
            last[a],
            last[v] - first[v],
            math.fsum(f["values"][a] for f in frames) / WINDOW,
            last[c] - first[c],
            last[c] - last[axis] + lag * last[v],
            last[v] * ages["encoder"] * 1e-9,
        ))
    return out


def _split(ids: list[str]) -> dict:
    # The assignment is independent of signal values, labels and window counts.
    ranked = sorted(ids, key=lambda s: _digest(["kinet.split/1", s]))
    holdout = (len(ids) + 4) // 5
    return {"train": sorted(ranked[holdout:]), "test": sorted(ranked[:holdout])}


def _examples(frames: list[dict]) -> Iterator[tuple[list[dict], list[float]]]:
    """Only the encoder at the target tick contributes future measurements."""
    valid = [_usable(f) for f in frames]
    for end in range(WINDOW - 1, len(frames) - HORIZON):
        start = end + 1 - WINDOW
        target = frames[end + HORIZON]
        # _group checks that every step is a positive integer number of ticks.
        if target["t_ns"] - frames[start]["t_ns"] != (WINDOW - 1 + HORIZON) * STEP_NS:
            continue
        if not all(valid[start:end + 1]) or not _usable(target, {"encoder": ("x", "y")}):
            continue
        present = frames[end]["values"]
        delta = [target["values"][k] - present[k] for k in ("x", "y")]
        yield frames[start:end + 1], delta


def _group(frames: list[dict], *, compact: bool) -> dict[str, list[dict]]:
    if not isinstance(frames, list) or not 1 <= len(frames) <= _MAX_FRAMES:
        raise ValueError(f"Expected 1 to {_MAX_FRAMES} aligned frames")
    groups = {}
    for raw in frames:
        frame = _project(raw)
        if compact and frame != raw:
            raise ValueError("Unexpected fields in compact dataset frame")
        group = groups.setdefault(frame["seq"], [])
        if group:
            _check_step(group[-1], frame)
        group.append(frame)
    if not 2 <= len(groups) <= _MAX_SEQUENCES:
        raise ValueError(f"Learning needs 2 to {_MAX_SEQUENCES} independent sequences")
    return dict(sorted(groups.items()))


def _summarize(groups: dict, split: dict) -> dict:
    counts = {"train": 0, "test": 0, "skipped": 0}
    signatures = set()
    for part, ids in split.items():
        for seq in ids:
            frames = groups[seq]
            n = sum(1 for _ in _examples(frames))
            if not n:
                raise ValueError("Each sequence needs at least one complete 9-tick example")
            # Catch copied trajectories even under another ID or time origin.
            sig = _digest([[f["t_ns"] - frames[0]["t_ns"], f["values"]] for f in frames])
            if sig in signatures:
                raise ValueError("Repeated sequence content would compromise the split")
            signatures.add(sig)
            counts[part] += n
            counts["skipped"] += len(frames) - (WINDOW - 1 + HORIZON) - n
    if counts["train"] < 2:
        raise ValueError("Training needs at least two valid examples")
    return counts


def _partition(groups: dict, subjects: dict | None) -> dict:
    if subjects is None:
        return _split(list(groups))
    if (type(subjects) is not dict or subjects.keys() != groups.keys()
            or any(not _is_seq(value) for value in subjects.values())):
        raise ValueError("Assign one pseudonymous group ID to every sequence.")
    unique = sorted(set(subjects.values()))
    if len(unique) < 2:
        raise ValueError("Learning needs at least two independent groups.")
    split = _split(unique)
    return {part: sorted(seq for seq, subject in subjects.items() if subject in ids)
            for part, ids in split.items()}


def _provenance(subjects, journal_head):
    if journal_head is not None and not _is_hash(journal_head):
        raise ValueError("Expected a verified journal head.")
    if subjects is None and journal_head is None:
        return {}
    return {"subjects": None if subjects is None else subjects.copy(),
            "journal_head": journal_head}


def build(frames: list[dict], source_id: str, *, hz: int = HZ, subjects=None,
          journal_head=None) -> dict:
    """Optional grouping keeps every episode of a subject in one partition."""
    if type(hz) is not int or hz != HZ:
        raise ValueError("The v1 predictor requires 20 Hz alignment")
    if not _is_hash(source_id):
        raise ValueError("source_id must be a lowercase SHA-256 digest")
    groups = _group(frames, compact=False)
    split = _partition(groups, subjects)
    extra = _provenance(subjects, journal_head)
    return _seal(GROUP_SCHEMA if extra else SCHEMA, source_id=source_id, hz=HZ,
                 window=WINDOW, horizon_ms=HORIZON_MS, split=split,
                 counts=_summarize(groups, split),
                 frames=[f for group in groups.values() for f in group], **extra)


def _verified(data: dict) -> dict:
    grouped = isinstance(data, dict) and data.get("schema") == GROUP_SCHEMA
    keys = {"source_id", "hz", "window", "horizon_ms", "split", "counts", "frames"}
    _check(data, GROUP_SCHEMA if grouped else SCHEMA,
           keys | ({"subjects", "journal_head"} if grouped else set()))
    _check_timing(data)
    if not _is_hash(data["source_id"]):
        raise ValueError("Invalid dataset source digest")
    groups = _group(data["frames"], compact=True)
    split = _partition(groups, data.get("subjects"))
    if grouped and (data["version"] == "0.1.0" or not _provenance(
            data["subjects"], data["journal_head"])):
        raise ValueError("Expected group or journal provenance.")
    if data["split"] != split:
        raise ValueError("Expected the canonical, disjoint whole-sequence split")
    if (data["counts"] != _summarize(groups, split)
            or any(type(n) is not int for n in data["counts"].values())):
        raise ValueError("Dataset example counts do not match its frames")
    return groups


def with_producer_for_replay(artifact: dict, producer: str) -> dict:
    """Rebuild an expected historical envelope for verification only."""
    if producer not in PRODUCERS:
        raise ValueError("Unknown producer version.")
    body = {k: v for k, v in artifact.items() if k != "sha256"}
    body["version"] = producer
    return {**body, "sha256": _digest(body)}


def validate(data: dict) -> None:
    """Check shape, integrity, chronology, independent groups and support."""
    _verified(data)


def windows(data: dict, part: str) -> Iterator[tuple[list[dict], list[float]]]:
    """Yield (historical frames, [dx, dy] in metres) without mutating data."""
    if part not in ("train", "test"):
        raise ValueError("Expected train or test partition")
    groups = _verified(data)
    for seq in tuple(data["split"][part]):
        for window, target in _examples(groups[seq]):
            # Adjacent examples overlap. Do not share mutable frames with a consumer.
            yield [_project(f) for f in window], target
