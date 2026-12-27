"""End-to-end and independent numeric checks for Kinet's offline predictor."""

from copy import deepcopy
from hashlib import sha256
import json
import math
import unittest

from kinet import core, dataset, learning, runtime, synthetic


def reseal(artifact):
    """Recompute the public checksum to exercise schema checks independently."""
    body = {k: v for k, v in artifact.items() if k != "sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
    artifact["sha256"] = sha256(raw.encode("ascii")).hexdigest()
    return artifact


def straight(n=22, sequences=5):
    """An exact, binary-representable constant-velocity reference trajectory."""
    frames = []
    for i in range(sequences):
        for j in range(n):
            x, y = i + j / 16, -i - j / 8
            frames.append({
                "seq": f"trip-{i}", "t_ns": j * 50_000_000, "flags": [],
                "values": {"x": x, "y": y, "vx": 1.25, "vy": -2.5, "ax": 0, "ay": 0,
                           "cx": x, "cy": y, "battery": 96},
                "ages_ns": {"encoder": 0, "imu": 0, "vision": 0, "telemetry": 0},
                "gray8": None,
            })
    return frames


def raw_features(window):
    """Independent feature extraction using the published coordinate order."""
    old, now = window[0]["values"], window[4]["values"]
    ve = window[4]["ages_ns"]["encoder"] / 1_000_000_000
    vi = window[4]["ages_ns"]["vision"] / 1_000_000_000
    return [
        now["vx"], now["ax"], now["vx"] - old["vx"],
        sum(f["values"]["ax"] for f in window) / 5, now["cx"] - old["cx"],
        now["cx"] - now["x"] + now["vx"] * (vi - ve), now["vx"] * ve,
        now["vy"], now["ay"], now["vy"] - old["vy"],
        sum(f["values"]["ay"] for f in window) / 5, now["cy"] - old["cy"],
        now["cy"] - now["y"] + now["vy"] * (vi - ve), now["vy"] * ve,
    ]


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.frames = straight()
        self.data = dataset.build(self.frames, "1" * 64)

    def test_exact_velocity_and_read_only_inputs(self):
        self.assertEqual(self.data["counts"], {"train": 56, "test": 14, "skipped": 0})
        self.assertTrue(set(self.data["split"]["train"]).isdisjoint(self.data["split"]["test"]))
        before = deepcopy(self.data)
        model = learning.fit(self.data)
        bundle = runtime.convert(model)
        stream = dataset.windows(self.data, "test")
        window, target = next(stream)
        self.assertEqual(target, [0.25, -0.5])
        self.assertEqual(runtime.predict(bundle, window), target)
        report = learning.evaluate(model, self.data)
        for k in ("rmse_m", "baseline_rmse_m", "mae_m", "baseline_mae_m"):
            self.assertEqual(report[k], 0.0)
        window[1]["values"]["x"] = 900
        following, _ = next(stream)
        self.assertNotEqual(following[0]["values"]["x"], 900)
        self.assertEqual(self.data, before)
        self.assertEqual(self.frames, straight())
        self.assertNotIn("battery", self.data["frames"][0]["values"])
        self.assertNotIn("gray8", self.data["frames"][0])

    def test_no_future_features(self):
        seq = self.data["split"]["test"][0]
        ref, truth = next(dataset.windows(self.data, "test"))
        changed = deepcopy(self.frames)
        for frame in changed:
            if frame["seq"] == seq and frame["t_ns"] > ref[-1]["t_ns"]:
                frame["values"]["x"] += 2.5
                frame["values"]["ax"] = 400
                frame["values"]["cx"] = -123
        alt = dataset.build(changed, "2" * 64)
        win, label = next(dataset.windows(alt, "test"))
        self.assertEqual(win, ref)
        self.assertEqual(label, [truth[0] + 2.5, truth[1]])
        self.assertEqual(learning.fit(alt), learning.fit(self.data))
        self.assertGreater(learning.evaluate(learning.fit(self.data), alt)["rmse_m"], 0)

    def test_dropped_observations_and_gaps(self):
        frames = deepcopy(self.frames)
        frames[8]["values"]["ax"] = None
        frames[8]["flags"] = ["missing:imu"]
        changed = dataset.build(frames, "2" * 64)
        # Future IMU quality cannot affect a window's encoder-only label.
        self.assertEqual(changed["counts"]["skipped"], 5)
        frames = deepcopy(self.frames)
        del frames[10]
        data = dataset.build(frames, "3" * 64)
        self.assertEqual(data["counts"]["skipped"], 8)
        for part in ("train", "test"):
            for window, target in dataset.windows(data, part):
                self.assertEqual(window[-1]["t_ns"] - window[0]["t_ns"], 200_000_000)
                self.assertEqual(target, [0.25, -0.5])

    def test_bad_times_and_insufficient_sequences(self):
        for invalid in ([], straight(n=8), straight(n=9, sequences=2), straight(sequences=1)):
            with self.assertRaises(ValueError):
                dataset.build(invalid, "1" * 64)
        for t in (-1, 0, 1, 50_000_001, True, 1e8):
            frames = deepcopy(self.frames)
            frames[2]["t_ns"] = t
            with self.subTest(t=t), self.assertRaises(ValueError):
                dataset.build(frames, "1" * 64)
        with self.assertRaises(ValueError):
            dataset.build(self.frames, "1" * 64, hz=10)
        with self.assertRaises(ValueError):
            dataset.build(self.frames, "unknown")
        with self.assertRaises(ValueError):
            next(dataset.windows(self.data, "validation"))

    def test_duplicate_sequence_under_another_id(self):
        frames = deepcopy(self.frames)
        for old in self.frames[:22]:
            frames.append(dict(old, seq="copy", t_ns=old["t_ns"] + 1_000_000_000))
        with self.assertRaisesRegex(ValueError, "Repeated sequence"):
            dataset.build(frames, "1" * 64)

    def test_tampered_or_overlapping_split(self):
        broken = deepcopy(self.data)
        broken["frames"][0]["values"]["vx"] = 1.0
        with self.assertRaisesRegex(ValueError, "checksum"):
            learning.fit(broken)
        with self.assertRaisesRegex(ValueError, "training sequences"):
            learning.evaluate(learning.fit(self.data), reseal(broken))
        for mutation in (
            lambda d: d["split"]["train"].append(d["split"]["test"][0]),
            lambda d: d["counts"].update(skipped=7),
            lambda d: d.update(window=10),
            lambda d: d["frames"][0].update(annotation="unexpected"),
        ):
            broken = deepcopy(self.data)
            mutation(broken)
            with self.assertRaises(ValueError):
                dataset.validate(reseal(broken))


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = learning.fit(dataset.build(straight(), "3" * 64))
        cls.bundle = runtime.convert(cls.model)

    def setUp(self):
        self.window = straight()[10:15]

    def test_missing_bad_or_future_inputs(self):
        for mutation in (
            lambda w: w.pop(),
            lambda w: w.append(w[-1]),
            lambda w: w[2].update(seq="other"),
            lambda w: w[1].update(t_ns=w[0]["t_ns"]),
            lambda w: w[4]["ages_ns"].update(vision=90_000_000),  # source clock regressed
            lambda w: w[0]["ages_ns"].update(vision=180_000_001),
            lambda w: w[0]["ages_ns"].update(encoder=-1),
            lambda w: w[0]["ages_ns"].update(imu=None),
            lambda w: w[0]["values"].pop("x"),
            lambda w: w[1]["values"].update(cy=None),
            lambda w: w[2]["values"].update(ax=float("nan")),
            lambda w: w[3]["values"].update(vy=float("inf")),
            lambda w: w[4]["values"].update(vx=True),
            lambda w: w[0]["values"].update(x=10**400),
            lambda w: w[1].update(flags=["unknown:vision"]),
            lambda w: w[0].update(flags=["late:imu", "late:imu"]),
        ):
            window = deepcopy(self.window)
            mutation(window)
            with self.subTest(window=window), self.assertRaises(ValueError):
                runtime.predict(self.bundle, window)

    def test_flags_and_freshness_bounds(self):
        for status in ("stale", "missing", "invalid", "suspect", "gap"):
            for stream in ("imu", "encoder", "vision"):
                self.window[2]["flags"] = [f"{status}:{stream}"]
                with self.subTest(status=status, stream=stream), self.assertRaises(ValueError):
                    runtime.predict(self.bundle, self.window)
        for frame in self.window:
            frame["flags"] = ["late:imu", "missing:telemetry"]
            frame["ages_ns"].update(dataset.MAX_AGE_NS)
        self.assertEqual(runtime.predict(self.bundle, self.window), [0.25, -0.5])

    def test_independent_affine_golden_window(self):
        bundle = deepcopy(self.bundle)
        bundle["matrix"] = [list(range(1, 15)), list(range(-14, 0))]
        bundle["bias"] = [0.25, -0.5]
        for i, f in enumerate(self.window):
            f["values"].update(x=2+i/10, y=-4+i/5, vx=1+i/10, vy=-2+i/5,
                               ax=2+i, ay=-1+i, cx=3+i/20, cy=-2+i/10)
            f["ages_ns"].update(encoder=20_000_000, imu=10_000_000, vision=100_000_000)
        hand = [1.4, 6, 0.4, 4, 0.2, 0.912, 0.028, -1.2, 3, 0.8, 1, 0.4, 1.504, -0.024]
        expected = [0.25 + sum((i + 1) * v for i, v in enumerate(hand)),
                    -0.5 + sum((i - 14) * v for i, v in enumerate(hand))]
        self.assertLess(math.dist(runtime.predict(reseal(bundle), self.window), expected), 1e-12)

    def test_snapshot_and_target_isolation(self):
        bundle = deepcopy(self.bundle)
        adapter = runtime.SoftwareAdapter(bundle)
        self.assertIsInstance(adapter, runtime.Predictor)
        self.assertNotIn("train_ids", bundle)
        bundle["matrix"][0][0] += 99
        self.assertEqual(adapter.predict(self.window), [0.25, -0.5])
        with self.assertRaisesRegex(ValueError, "checksum"):
            runtime.predict(bundle, self.window)
        with self.assertRaises(ValueError):
            runtime.convert(self.model, target="hardware")

    def test_stream_restarts_on_each_explicit_gap(self):
        for channel in ("imu", "encoder", "vision"):
            with self.subTest(channel=channel):
                frames = straight(n=12, sequences=1)
                frames[5]["flags"] = [f"gap:{channel}"]
                stream = runtime.StreamPredictor(runtime.SoftwareAdapter(self.bundle))
                results = [stream.push(frame) for frame in frames]
                self.assertEqual(results[:4], [None] * 4)
                self.assertEqual(results[4], [0.25, -0.5])
                # The flagged frame is dropped, then four fresh frames warm up.
                self.assertEqual(results[5:10], [None] * 5)
                self.assertEqual(results[10:], [[0.25, -0.5]] * 2)
                for end in range(5, 10):
                    with self.assertRaises(ValueError):
                        runtime.predict(self.bundle, frames[end-4:end+1])
                self.assertEqual(runtime.predict(self.bundle, frames[6:11]), results[10])

    def test_stream_sequence_jump_dropout_and_seek(self):
        frames = straight(n=25, sequences=2)
        stream = runtime.StreamPredictor(runtime.SoftwareAdapter(self.bundle))
        for i in range(4):
            self.assertIsNone(stream.push(frames[i]))
            frames[i]["values"]["x"] = None  # the caller can reuse its frame object
        self.assertEqual(stream.push(frames[4]), [0.25, -0.5])
        frames[5]["flags"] = ["gap:telemetry"]
        self.assertEqual(stream.push(frames[5]), [0.25, -0.5])
        # Skip tick 6. Tick 7 starts a new history.
        self.assertEqual([stream.push(f) for f in frames[7:11]], [None] * 4)
        self.assertEqual(stream.push(frames[11]), [0.25, -0.5])
        frames[12]["values"]["ax"] = None
        self.assertEqual([stream.push(f) for f in frames[12:17]], [None] * 5)
        self.assertEqual(stream.push(frames[17]), [0.25, -0.5])
        with self.assertRaises(ValueError):
            stream.push(frames[16])
        self.assertEqual([stream.push(f) for f in frames[18:22]], [None] * 4)
        self.assertEqual(stream.push(frames[22]), [0.25, -0.5])
        self.assertEqual([stream.push(f) for f in frames[25:29]], [None] * 4)
        self.assertEqual(stream.push(frames[29]), [0.25, -0.5])
        stream.reset()
        self.assertIsNone(stream.push(frames[25]))

    def test_invalid_adapter_output_clears_stream(self):
        class BadAdapter:
            def predict(self, window):
                return [1.0, float("nan")]

        with self.assertRaises(ValueError):
            runtime.StreamPredictor(object())
        stream = runtime.StreamPredictor(BadAdapter())
        for frame in self.window[:4]:
            self.assertIsNone(stream.push(frame))
        with self.assertRaisesRegex(ValueError, "finite displacement"):
            stream.push(self.window[-1])
        self.assertIsNone(stream.push(self.window[0]))

    def test_model_and_bundle_validation_after_rehash(self):
        for artifact, check, changes in [
            (self.model, runtime.convert, [{"scale": [0] * 14}, {"weights": [[0], [0]]},
                                          {"intercept": [True, False]}, {"train_ids": ["dup", "dup"]}]),
            (self.bundle, runtime.validate, [{"outputs": ["dy_m", "dx_m"]}, {"target": "unknown"},
                                             {"matrix": [[0] * 14]}, {"bias": [None, 0]}]),
        ]:
            for change in changes + [{"schema": "unknown"}, {"version": "unknown"}, {"hz": 20.0},
                                     {"features": artifact["features"][::-1]}, {"extra": 1}]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    check(reseal({**artifact, **change}))
        with self.assertRaises(ValueError):
            runtime.validate({**self.bundle, "bias": [math.inf, 0]})


class SyntheticAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recording = synthetic.generate()
        source_id = sha256(core.dumps(recording).encode("utf-8")).hexdigest()
        cls.data = dataset.build(core.align(recording), source_id)
        cls.model = learning.fit(cls.data)
        cls.bundle = runtime.convert(cls.model)

    def test_reproducible_full_sequence_split(self):
        for stream, age in dataset.MAX_AGE_NS.items():
            self.assertEqual(core.TTL_NS[stream], age)
        self.assertEqual(self.data["split"]["test"], ["S005", "S006"])
        self.assertEqual(learning.fit(json.loads(json.dumps(self.data))), self.model)
        self.assertEqual(runtime.convert(json.loads(json.dumps(self.model))), self.bundle)

    def test_ridge_normal_equations(self):
        # Independent optimality check, including unpenalized bias.
        m = self.model
        totals = [[0.0] * 15 for _ in range(2)]
        n = 0
        for window, target in dataset.windows(self.data, "train"):
            raw = raw_features(window)
            z = [(v - m["mean"][i]) / m["scale"][i] for i, v in enumerate(raw)]
            for axis, vel in enumerate(("vx", "vy")):
                pred = 0.2 * window[-1]["values"][vel] + m["intercept"][axis]
                pred += sum(w * value for w, value in zip(m["weights"][axis], z))
                for i, value in enumerate(z + [1.0]):
                    totals[axis][i] += (pred - target[axis]) * value
            n += 1
        self.assertEqual(n, m["train_samples"])
        for axis, row in enumerate(totals):
            self.assertLess(abs(row[-1] / n), 1e-12)
            for i in range(14):
                self.assertLess(abs(row[i] / n + m["ridge"] * m["weights"][axis][i]), 1e-12)

    def test_stream_matches_all_eligible_synthetic_windows(self):
        adapter = runtime.SoftwareAdapter(self.bundle)
        runner = runtime.StreamPredictor(adapter)
        observed = {}
        for frame in self.data["frames"]:
            delta = runner.push(frame)
            if delta is not None:
                observed[frame["seq"], frame["t_ns"]] = delta
        # A live predictor can also run at the last ticks without a future label.
        valid = 0
        for part in ("train", "test"):
            for window, _ in dataset.windows(self.data, part):
                key = (window[-1]["seq"], window[-1]["t_ns"])
                self.assertEqual(observed[key], adapter.predict(window))
                valid += 1
        self.assertGreater(len(observed), valid)

    def test_held_out_report_and_deployment_against_independent_math(self):
        report = learning.evaluate(self.model, self.data)
        package = json.loads(json.dumps(self.bundle))
        adapter = runtime.SoftwareAdapter(package)
        errors, baseline = [], []
        for window, target in dataset.windows(self.data, "test"):
            self.assertNotIn(window[-1]["seq"], self.model["train_ids"])
            raw = raw_features(window)
            expected = [b + sum(w * v for w, v in zip(row, raw))
                        for b, row in zip(package["bias"], package["matrix"])]
            self.assertLess(math.dist(adapter.predict(window), expected), 1e-12)
            self.assertLess(math.dist(learning.predict(self.model, window), expected), 1e-12)
            errors.append(math.dist(target, expected))
            baseline.append(math.dist(target, [0.2 * raw[0], 0.2 * raw[7]]))
        self.assertEqual(report["test_samples"], len(errors))
        self.assertEqual(set(report["per_sequence"]), set(self.data["split"]["test"]))
        for prefix, values in [("", errors), ("baseline_", baseline)]:
            self.assertAlmostEqual(report[prefix + "mae_m"], sum(values) / len(values))
            self.assertAlmostEqual(report[prefix + "rmse_m"],
                                   math.sqrt(sum(v ** 2 for v in values) / len(values)))
        self.assertLess(report["rmse_m"], report["baseline_rmse_m"])
