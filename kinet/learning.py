"""Training and held-out evaluation of a small temporal residual model."""

from __future__ import annotations

import math

from . import dataset as ds

SCHEMA = "kinet.ridge/1"
RIDGE = 0.001
_WIDTH = len(ds.FEATURES)


def _dot(left, right) -> float:
    return math.fsum(a * b for a, b in zip(left, right, strict=True))


def _solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Cholesky solve for a symmetric positive definite ridge system."""
    n = len(rhs)
    lower = [[] for _ in range(n)]
    for i, row in enumerate(lower):
        for j in range(i):
            row.append((matrix[i][j] - _dot(row, lower[j][:j])) / lower[j][j])
        pivot = matrix[i][i] - _dot(row, row)
        if pivot <= 0 or not math.isfinite(pivot):
            raise ValueError("Training system could not be factored safely")
        row.append(math.sqrt(pivot))

    # Solve L y = rhs, then L^T x = y.
    y, x = [], [0.0] * n
    for i, row in enumerate(lower):
        y.append((rhs[i] - _dot(row[:i], y)) / row[i])
    for i in reversed(range(n)):
        tail = math.fsum(lower[j][i] * x[j] for j in range(i + 1, n))
        x[i] = (y[i] - tail) / lower[i][i]
    return x


def _baseline(window: list[dict]) -> list[float]:
    return [ds.SECONDS * window[-1]["values"][key] for key in ("vx", "vy")]


def _train_digest(groups: dict, ids: list[str]) -> str:
    return ds._digest([groups[seq] for seq in ids])


def fit(data: dict) -> dict:
    """Fit only training windows, including their scaling and residual means."""
    groups = ds._verified(data)
    ids = data["split"]["train"]
    rows, errors = [], [[], []]
    for seq in ids:
        for window, target in ds._examples(groups[seq]):
            rows.append(ds._features(window))
            for values, truth, base in zip(errors, target, _baseline(window), strict=True):
                values.append(truth - base)

    # Standardize using training moments. Near-constant inputs use unit scale.
    n = len(rows)
    mean, scale, columns = [], [], []
    for col in zip(*rows, strict=True):
        mu = math.fsum(col) / n
        sigma = math.sqrt(math.fsum((v - mu) ** 2 for v in col) / n)
        if sigma < 1e-6:
            sigma = 1.0
        mean.append(mu)
        scale.append(sigma)
        columns.append([(v - mu) / sigma for v in col])
    gram = [[_dot(a, b) / n for b in columns] for a in columns]
    for i in range(_WIDTH):
        gram[i][i] += RIDGE

    intercept, weights = [], []
    for values in errors:
        bias = math.fsum(values) / n
        centered = [v - bias for v in values]
        intercept.append(bias)
        weights.append(_solve(gram, [_dot(col, centered) / n for col in columns]))

    model = ds._seal(
        SCHEMA, train_ids=ids.copy(), train_samples=n, train_sha256=_train_digest(groups, ids),
        hz=ds.HZ, window=ds.WINDOW, horizon_ms=ds.HORIZON_MS, features=ds.FEATURES.copy(),
        ridge=RIDGE, mean=mean, scale=scale, intercept=intercept, weights=weights,
    )
    validate(model)
    return model


def _vector(values, size: int) -> bool:
    return isinstance(values, list) and len(values) == size and all(ds._real(v) for v in values)


def validate(model: dict) -> None:
    """Verify model identity, provenance fields, dimensions and numeric domains."""
    ds._check(model, SCHEMA, {
        "train_ids", "train_samples", "train_sha256", "hz", "window", "horizon_ms",
        "features", "ridge", "mean", "scale", "intercept", "weights",
    })
    ids = model["train_ids"]
    if (not isinstance(ids, list) or not 1 <= len(ids) < ds._MAX_SEQUENCES
            or not all(ds._is_seq(s) for s in ids) or ids != sorted(set(ids))
            or not ds._is_hash(model["train_sha256"])
            or type(model["train_samples"]) is not int
            or not max(2, len(ids)) <= model["train_samples"] <= ds._MAX_FRAMES):
        raise ValueError("Invalid training provenance")
    ds._check_timing(model)
    if model["features"] != ds.FEATURES or model["ridge"] != RIDGE:
        raise ValueError("Unsupported predictor order or regularization")
    if (not _vector(model["mean"], _WIDTH) or not _vector(model["scale"], _WIDTH)
            or any(s < 1e-6 for s in model["scale"])
            or not _vector(model["intercept"], 2)
            or not isinstance(model["weights"], list) or len(model["weights"]) != 2
            or not all(_vector(row, _WIDTH) for row in model["weights"])):
        raise ValueError("Invalid model matrix, scales or coefficients")


def _predict(model: dict, window: list[dict]) -> list[float]:
    z = [(value - mu) / sigma for value, mu, sigma in
         zip(ds._features(window), model["mean"], model["scale"], strict=True)]
    return [base + bias + _dot(row, z) for base, bias, row in
            zip(_baseline(window), model["intercept"], model["weights"], strict=True)]


def predict(model: dict, window: list[dict]) -> list[float]:
    """Reference path before deployment conversion. Returns [dx, dy] in metres."""
    validate(model)
    return _predict(model, ds.checked_window(window))


def _metrics(errors: list[tuple[float, float]]) -> dict:
    def summary(index: int) -> tuple[float, float]:
        # Each entry is the Euclidean displacement error for that window.
        distances = [e[index] for e in errors]
        return (math.sqrt(math.fsum(d * d for d in distances) / len(distances)),
                math.fsum(distances) / len(distances))

    rmse, mae = summary(0)
    baseline_rmse, baseline_mae = summary(1)
    return {"rmse_m": rmse, "mae_m": mae,
            "baseline_rmse_m": baseline_rmse, "baseline_mae_m": baseline_mae}


def evaluate(model: dict, data: dict) -> dict:
    """Score the model and constant velocity on identical held-out windows."""
    validate(model)
    groups = ds._verified(data)
    ids = data["split"]["train"]
    if (model["train_ids"] != ids or model["train_samples"] != data["counts"]["train"]
            or model["train_sha256"] != _train_digest(groups, ids)):
        raise ValueError("Model training sequences do not match this dataset")
    errors, per_sequence = [], {}
    for seq in data["split"]["test"]:
        local = [
            (math.dist(target, _predict(model, window)), math.dist(target, _baseline(window)))
            for window, target in ds._examples(groups[seq])
        ]
        per_sequence[seq] = {"samples": len(local), **_metrics(local)}
        errors.extend(local)
    return {
        "model_sha256": model["sha256"], "dataset_sha256": data["sha256"],
        "train_samples": model["train_samples"], "test_samples": len(errors),
        "horizon_ms": ds.HORIZON_MS, "per_sequence": per_sequence, **_metrics(errors),
    }
