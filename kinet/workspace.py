"""Application layer used by both the terminal and the local workbench."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from functools import cached_property

from . import __version__, core, dataset, learning, runtime

STREAMS = ("encoder", "imu", "vision", "telemetry")
HZ = 20
MAX_LABELS = 1000
MAX_BYTES = 16 * 1024 * 1024


def encode(value: object, pretty: bool = False) -> str:
    options = {"indent": 2} if pretty else {"separators": (",", ":")}
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, **options) + "\n"


def decode(text: str) -> object:
    """Reject duplicate fields, overflow and non-JSON numbers at the boundary."""

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate object key.")
            result[key] = value
        return result

    def number(token):
        x = float(token)
        if not math.isfinite(x):
            raise ValueError("Expected finite values.")
        return x

    try:
        value = json.loads(text, parse_constant=number, parse_float=number, object_pairs_hook=pairs)
        # Escaped lone UTF-16 surrogates are valid to Python's decoder but break UTF-8 output.
        encode(value).encode("utf-8")
        return value
    except (RecursionError, UnicodeError, ValueError) as exc:
        raise ValueError("Invalid JSON. Check syntax, duplicate keys, numbers and UTF-8.") from exc


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_labels(obj, source_id: str, by_seq: dict) -> list[dict]:
    if (type(obj) is not dict or set(obj) != {"schema", "source_id", "labels"}
            or obj["schema"] != "kinet.labels/1" or obj["source_id"] != source_id):
        raise ValueError("Use a Kinet label file from this recording.")
    rows = obj["labels"]
    if type(rows) is not list or len(rows) > MAX_LABELS:
        raise ValueError(f"Expected up to {MAX_LABELS} labels.")
    keys = {"seq", "start_ns", "end_ns", "text"}
    result = []
    seen = set()
    for row in rows:
        if type(row) is not dict or set(row) != keys:
            raise ValueError("Label needs seq, start_ns, end_ns and text.")
        seq, a, b, text = (row[k] for k in ("seq", "start_ns", "end_ns", "text"))
        if type(seq) is not str or seq not in by_seq:
            raise ValueError("Unknown label sequence.")
        frames = by_seq[seq]
        if (type(a) is not int or type(b) is not int
                or not frames[0]["t_ns"] <= a <= b <= frames[-1]["t_ns"]):
            raise ValueError("The selected interval is outside the sequence or reversed.")
        if (type(text) is not str or not 1 <= len(text.strip()) <= 100
                or not text.isprintable()):
            raise ValueError("Label must contain 1–100 printable characters.")
        ident = (seq, a, b, text.strip())
        if ident in seen:
            raise ValueError("That label already exists.")
        seen.add(ident)
        result.append(dict(row, text=text.strip()))
    return result


class Workspace:
    """One in-memory recording. No server-side filenames or implicit persistence."""

    def __init__(self, recording: dict):
        self.recording = recording
        self.json = core.dumps(recording, "json")
        self.source_id = sha(self.json)
        self.events = core.events(recording)
        self.frames = core.align(recording, hz=HZ)
        self.by_seq = defaultdict(list)
        counts = defaultdict(Counter)
        for event in self.events:
            counts[event["seq"]][event["stream"]] += 1
        for frame in self.frames:
            self.by_seq[frame["seq"]].append(frame)
        if not self.frames:
            raise ValueError("This recording has no aligned frames.")
        self.sequences = [
            {"seq": seq, "frames": len(group), "duration_ns": group[-1]["t_ns"],
             "start_ns": group[0]["t_ns"], "counts": dict(counts[seq]),
             "flagged": sum(bool(f["flags"]) for f in group)}
            for seq, group in self.by_seq.items()
        ]
        self.labels: list[dict] = []
        self.revision = 0

    def summary(self) -> dict:
        return {
            "version": __version__, "source_id": self.source_id, "hz": HZ,
            "source": self.recording["source"], "events": len(self.events),
            "frames": len(self.frames), "sequences": self.sequences,
            "streams": self.recording["streams"],
            "flags": dict(Counter(flag for f in self.frames for flag in f["flags"])),
            "labels": self.labels, "revision": self.revision,
            "trained": "training" in self.__dict__,
        }

    def group(self, seq: str) -> list[dict]:
        if type(seq) is not str or seq not in self.by_seq:
            raise ValueError("Unknown sequence.")
        return self.by_seq[seq]

    @cached_property
    def _packets(self):
        return {(p["seq"], p["stream"], p["n"]): p for p in self.events}

    def inspect(self, seq: str, index: int, stream: str) -> dict:
        """Explain exactly which packet was visible at a given alignment tick."""
        group = self.group(seq)
        if type(index) is not int or not 0 <= index < len(group) or stream not in STREAMS:
            raise ValueError("Select a valid stream and aligned frame.")
        frame = group[index]
        n = frame["latest_n"][stream]
        packet = self._packets.get((seq, stream, n))
        info = None
        if packet is not None:
            info = {k: packet[k] for k in ("n", "source_ns", "received_ns", "t_ns")}
            info["values"] = {k: v for k, v in packet["values"].items() if k != "gray8"}
        return {"seq": seq, "stream": stream, "t_ns": frame["t_ns"],
                "flags": [f for f in frame["flags"] if f.endswith(":" + stream)],
                "age_ns": frame["ages_ns"][stream], "packet": info,
                "meta": self.recording["streams"].get(stream)}

    def label_file(self) -> dict:
        return {"schema": "kinet.labels/1", "source_id": self.source_id, "labels": self.labels}

    def replace_labels(self, obj, revision: int) -> dict:
        if type(revision) is not int or revision != self.revision:
            raise ValueError("Labels changed. Reload before editing.")
        self.labels = validate_labels(obj, self.source_id, self.by_seq)
        self.revision += 1
        return {"revision": self.revision, "labels": self.labels}

    @cached_property
    def data(self):
        return dataset.build(self.frames, self.source_id, hz=HZ)

    def split(self):
        return {key: self.data[key] for key in ("schema", "split", "counts", "source_id")}

    @cached_property
    def training(self) -> dict:
        model = learning.fit(self.data)
        metrics = learning.evaluate(model, self.data)
        bundle = runtime.convert(model)
        runtime.validate(bundle)
        return {"model": model, "metrics": metrics, "bundle": bundle}

    @cached_property
    def report(self):
        info = self.training
        bundle = info["bundle"]
        predictor = runtime.SoftwareAdapter(bundle)
        samples = []
        for window, target in dataset.windows(self.data, "test"):
            frame = window[-1]
            pred = predictor.predict(window)
            values = frame["values"]
            baseline = [values[k] * .2 for k in ("vx", "vy")]
            samples.append({
                "seq": frame["seq"], "t_ns": frame["t_ns"], "target": target,
                "prediction": pred, "baseline": baseline,
            })
        return {"metrics": info["metrics"], "split": self.split(), "samples": samples,
                "window": runtime.WINDOW, "bundle_sha256": bundle["sha256"]}

    def infer(self, seq: str, index: int, bundle=None) -> dict:
        group = self.group(seq)
        if type(index) is not int or not runtime.WINDOW - 1 <= index < len(group):
            raise ValueError(f"Select a frame with at least {runtime.WINDOW - 1} predecessors.")
        if bundle is None:
            if "training" not in self.__dict__:
                raise ValueError("Train a model or load a bundle first.")
            bundle = self.training["bundle"]
        runtime.validate(bundle)
        window = group[index + 1 - runtime.WINDOW:index + 1]
        prediction = runtime.predict(bundle, window)
        point = group[index]
        return {"seq": seq, "t_ns": point["t_ns"], "horizon_ms": 200,
                "delta_m": prediction, "window": runtime.WINDOW,
                "bundle_sha256": bundle["sha256"]}

    def export(self, item: str) -> str:
        if item == "recording":
            return self.json
        if item == "csv":
            return core.dumps(self.recording, "csv")
        if item == "labels":
            return encode(self.label_file(), pretty=True)
        if item == "dataset":
            return encode(self.data)
        if item in ("model", "metrics", "bundle") and "training" in self.__dict__:
            return encode(self.training[item], pretty=item != "bundle")
        raise ValueError("This artifact is unavailable. Train before exporting a model.")
