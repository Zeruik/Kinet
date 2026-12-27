"""Portable affine model export and data-only, offline software inference."""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable

from . import dataset as ds

SCHEMA = "kinet.affine/1"
WINDOW = ds.WINDOW
TARGET = "software"
_OUTPUTS = ["dx_m", "dy_m"]


@runtime_checkable
class Predictor(Protocol):
    """Adapter seam. Input is data only. Output is a displacement, never a command."""

    def predict(self, window: list[dict]) -> list[float]:
        """Consume exactly WINDOW chronological aligned frames and return [dx, dy]."""
        ...


def convert(model: dict, *, target: str = TARGET) -> dict:
    """Fold z-scoring and the velocity baseline into a 2×14 affine transform."""
    from . import learning

    if target != TARGET:
        raise ValueError("Only the offline software target is available")
    learning.validate(model)
    matrix, bias = [], []
    for axis, weights, intercept in zip(("x", "y"), model["weights"], model["intercept"],
                                        strict=True):
        row = [w / scale for w, scale in zip(weights, model["scale"], strict=True)]
        correction = math.fsum(w * mu for w, mu in zip(row, model["mean"], strict=True))
        bias.append(intercept - correction)
        row[ds.FEATURES.index(f"{axis}.velocity")] += ds.SECONDS
        matrix.append(row)
    bundle = ds._seal(
        SCHEMA, target=TARGET, model_sha256=model["sha256"], hz=ds.HZ, window=WINDOW,
        horizon_ms=ds.HORIZON_MS, features=ds.FEATURES.copy(), outputs=_OUTPUTS.copy(),
        matrix=matrix, bias=bias,
    )
    validate(bundle)
    return bundle


def validate(bundle: dict) -> None:
    """Fail closed on unknown targets, reordered inputs or malformed weights."""
    ds._check(bundle, SCHEMA, {"target", "model_sha256", "hz", "window", "horizon_ms",
                              "features", "outputs", "matrix", "bias"})
    ds._check_timing(bundle)
    if (bundle["target"] != TARGET or not ds._is_hash(bundle["model_sha256"])
            or bundle["features"] != ds.FEATURES or bundle["outputs"] != _OUTPUTS):
        raise ValueError("Incompatible target, model identity or feature order")
    matrix, bias = bundle["matrix"], bundle["bias"]
    if (not isinstance(matrix, list) or len(matrix) != 2
            or any(not isinstance(row, list) or len(row) != len(ds.FEATURES)
                   or not all(ds._real(w) for w in row) for row in matrix)
            or not isinstance(bias, list) or len(bias) != 2 or not all(ds._real(b) for b in bias)):
        raise ValueError("Expected a finite 2-row weight matrix and 2-element bias")


class SoftwareAdapter:
    """Verify and snapshot the model once. Validate every input window."""

    def __init__(self, bundle: dict):
        validate(bundle)
        self._matrix = tuple(tuple(row) for row in bundle["matrix"])
        self._bias = tuple(bundle["bias"])

    def predict(self, window: list[dict]) -> list[float]:
        features = ds._features(ds.checked_window(window))
        return [b + math.fsum(w * x for w, x in zip(row, features, strict=True))
                for b, row in zip(self._bias, self._matrix, strict=True)]


def predict(bundle: dict, window: list[dict]) -> list[float]:
    """Single-shot inference including bundle verification."""
    return SoftwareAdapter(bundle).predict(window)


class StreamPredictor:
    """Feed aligned replay ticks one at a time to a trusted software predictor."""

    def __init__(self, predictor: Predictor):
        if not isinstance(predictor, Predictor) or not callable(predictor.predict):
            raise ValueError("Expected an adapter with a predict(window) method")
        self._predictor = predictor
        self._history: list[dict] = []

    def reset(self) -> None:
        """Call before seeking or replaying a sequence from the beginning."""
        self._history = []

    def push(self, frame: dict) -> list[float] | None:
        """Return None during warmup or after a dropout. Reject malformed ticks."""
        # Commit history only after validation and successful prediction.
        history = self._history
        self.reset()
        current = ds._project(frame)
        if history and current["seq"] == history[-1]["seq"]:
            ds._check_step(history[-1], current)
            if current["t_ns"] - history[-1]["t_ns"] != ds.STEP_NS:
                history = []
        else:
            history = []
        if not ds._usable(current):
            return None
        window = history + [current]
        result = None
        if len(window) == WINDOW:
            # A custom adapter cannot alter the retained frame dictionaries.
            result = self._predictor.predict([ds._project(f) for f in window])
            if (not isinstance(result, list) or len(result) != 2
                    or not all(ds._real(v, 1e40) for v in result)):
                raise ValueError("Adapter must return two finite displacement values")
        self._history = window[-(WINDOW - 1):]
        return result
