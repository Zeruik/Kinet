"""Independent timestamp, interchange, simulation and playback checks."""

import base64
import copy
import json
import random
from pathlib import Path
import unittest
from unittest.mock import patch

from kinet import core, synthetic

MS = 1_000_000


def _encoder(n, ms, received=None, seq="A", flags=None):
    """A hand-authored zero-drift encoder with a pulse at each capture."""
    return {
        "seq": seq, "stream": "encoder", "n": n,
        "source_ns": ms * MS, "received_ns": (ms if received is None else received) * MS,
        "flags": [] if flags is None else flags,
        "values": {"x": n, "y": -n, "vx": 0.25, "vy": 1},
    }


def _record(*packets):
    return {
        "schema": "kinet.recording/1",
        "source": "import",
        "streams": {
            "encoder": {
                "device": "test.encoder", "clock": "local", "origin_ns": 0, "drift_ppm": 0,
                "frame": "world_xy", "units": {"x": "m", "y": "m", "vx": "m/s", "vy": "m/s"},
            },
        },
        "events": list(packets),
    }


class TimeTests(unittest.TestCase):
    def test_large_origin_and_signed_drift_correct_to_exact_second(self):
        origin = 8_000_000_000_000_003
        for ppm in (-10_000, -43, 0, 35, 10_000):
            with self.subTest(ppm=ppm):
                p = _encoder(0, 1000)
                p["source_ns"] = origin + 1_000_000_000 + 1_000 * ppm
                recording = _record(p)
                recording["streams"]["encoder"].update(origin_ns=origin, drift_ppm=ppm)
                e, = core.events(recording)
                self.assertEqual(e["t_ns"], 1_000_000_000)
                self.assertEqual(e["source_ns"], p["source_ns"])
                self.assertEqual(e["clock"], "local")
                self.assertEqual(e["frame"], "world_xy")
                self.assertEqual(e["units"]["vx"], "m/s")

    def test_reordered_late_packet_cannot_replace_fresher_data(self):
        # n=1 misses its natural deadline and arrives after n=2.
        r = _record(_encoder(2, 70), _encoder(3, 200), _encoder(1, 30, 145), _encoder(0, 0))
        before = copy.deepcopy(r)
        events = core.events(r)
        self.assertEqual([e["n"] for e in events], [0, 1, 2, 3])
        self.assertEqual([e["flags"] for e in events], [[], ["late"], ["gap"], []])
        a = core.align(r, hz=20)
        self.assertEqual([f["latest_n"]["encoder"] for f in a], [0, 0, 2, None, 3])
        self.assertEqual(a[1]["values"]["x"], 0)
        self.assertEqual(a[2]["values"]["x"], 2)
        self.assertIn("gap:encoder", a[2]["flags"])
        self.assertIn("late:encoder", a[3]["flags"])
        self.assertIn("stale:encoder", a[3]["flags"])
        self.assertEqual(a[3]["ages_ns"]["encoder"], 80 * MS)
        events[0]["values"]["x"] = -99
        events[0]["flags"].append("suspect")
        events[0]["units"]["vx"] = "km/h"
        self.assertEqual(r, before)
        r["events"].reverse()
        self.assertEqual(a, core.align(r, hz=20))

    def test_future_arrival_and_values_cannot_affect_prefix(self):
        r = _record(_encoder(0, 0), _encoder(1, 40, 110), _encoder(2, 100), _encoder(3, 150))
        a = core.align(r)
        self.assertEqual(a[1]["latest_n"]["encoder"], 0)
        self.assertEqual(a[2]["latest_n"]["encoder"], 2)
        r["events"][1]["values"]["x"] = 999
        self.assertEqual(core.align(r), a)
        del r["events"][1]
        self.assertEqual(core.align(r)[:3], a[:3])
        r["events"][-1]["values"]["x"] = -777
        self.assertEqual(core.align(r)[:3], a[:3])

    def test_ttl_boundary_missing_stream_and_recovery(self):
        frames = core.align(_record(_encoder(0, 0), _encoder(1, 80)), hz=1000)
        self.assertEqual(frames[60]["ages_ns"]["encoder"], 60 * MS)
        self.assertEqual(frames[60]["values"]["x"], 0)
        self.assertIsNone(frames[61]["values"]["x"])
        self.assertIsNone(frames[61]["latest_n"]["encoder"])
        self.assertIn("stale:encoder", frames[61]["flags"])
        self.assertIn("missing:vision", frames[61]["flags"])
        self.assertIsNone(frames[61]["ages_ns"]["vision"])
        self.assertEqual(frames[80]["values"]["x"], 1)
        self.assertNotIn("stale:encoder", frames[80]["flags"])

    def test_invalid_masks_even_when_previous_sample_is_fresh(self):
        r = _record(
            _encoder(0, 0), _encoder(1, 50, flags=["invalid"]),
            _encoder(2, 100, flags=["suspect"]),
        )
        a = core.align(r)
        self.assertIsNone(a[1]["values"]["vx"])
        self.assertIsNone(a[1]["latest_n"]["encoder"])
        self.assertIn("invalid:encoder", a[1]["flags"])
        self.assertEqual(a[2]["values"]["x"], 2)
        self.assertIn("suspect:encoder", a[2]["flags"])

    def test_sequences_reset_hold_and_numbering(self):
        r = _record(_encoder(0, 20, seq="B"), _encoder(0, 0, seq="A"))
        a = core.align(r, hz=50)
        self.assertEqual([(f["seq"], f["t_ns"]) for f in a], [("A", 0), ("B", 0), ("B", 20 * MS)])
        self.assertIsNone(a[1]["values"]["x"])
        self.assertNotIn("gap:encoder", a[2]["flags"])

    def test_irregular_grid_floor_includes_exact_endpoint(self):
        p = _encoder(0, 0)
        p["source_ns"] = p["received_ns"] = 666_666_666
        self.assertEqual(
            [f["t_ns"] for f in core.align(_record(p), hz=3)], [0, 333_333_333, 666_666_666],
        )

    def test_random_drift_and_transport_against_a_brute_force_oracle(self):
        rng = random.Random(853)
        for j in range(40):
            r = _record()
            ppm = rng.randint(-10_000, 10_000)
            origin = rng.randrange(10**14, 8 * 10**15)
            r["streams"]["encoder"].update(origin_ns=origin, drift_ppm=ppm)
            captures = {}
            t = 0
            for n in range(24):
                t += rng.randint(1, 45 * MS)
                if n and rng.random() < 0.1:
                    continue
                packet = _encoder(n, 0, seq=f"S{j}")
                local = round(t * (1_000_000 + ppm) / 1_000_000)
                packet["source_ns"] = origin + local
                packet["received_ns"] = t + rng.randint(100, 50 * MS)
                packet["flags"] = rng.choice([[], [], [], ["invalid"], ["suspect"]])
                r["events"].append(packet)
                captures[n] = round(local * 1_000_000 / (1_000_000 + ppm))
            rng.shuffle(r["events"])
            hz = rng.randint(1, 173)
            for index, frame in enumerate(core.align(r, hz=hz)):
                tick = index * 1_000_000_000 // hz
                latest = max(
                    (p for p in r["events"] if p["received_ns"] <= tick),
                    key=lambda p: p["n"], default=None,
                )
                expected = None
                if (latest is not None and "invalid" not in latest["flags"]
                        and tick - captures[latest["n"]] <= 60 * MS):
                    expected = latest["n"]
                self.assertEqual(frame["t_ns"], tick)
                self.assertEqual(frame["latest_n"]["encoder"], expected)

    def test_duplicate_clock_jump_and_impossible_arrivals(self):
        for packet in (
            _encoder(0, 50), _encoder(1, 40), _encoder(1, 39),
            _encoder(1, 70, 69), _encoder(1, 70, 2071), _encoder(1, 600_001),
        ):
            with self.subTest(packet=packet), self.assertRaises(ValueError):
                core.validate(_record(_encoder(0, 40), packet))
        core.validate(_record(_encoder(0, 40), _encoder(1, 70, 2070)))

    def test_bounded_grid_with_sparse_input(self):
        r = _record(_encoder(0, 0), _encoder(1, 600_000))
        with self.assertRaisesRegex(ValueError, "frames"):
            core.align(r, hz=1000)
        for hz in (0, -1, True, 1.5, 1001):
            with self.subTest(hz=hz), self.assertRaises(ValueError):
                core.align(r, hz=hz)


class InterchangeTests(unittest.TestCase):
    def test_published_csv_example_matches_published_json(self):
        doc = Path(__file__).resolve().parents[1] / "docs" / "FORMAT.md"
        guide = doc.read_text(encoding="utf-8")

        def example(kind):
            section = guide.split("```" + kind + "\n", 1)[1]
            return core.loads(section.split("```", 1)[0], kind)

        pulse = example("csv")
        self.assertEqual(pulse, example("json"))
        frames = core.align(pulse)
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[1]["ages_ns"]["encoder"], 50 * MS)
        self.assertIn("gap:encoder", frames[2]["flags"])

    def test_csv_and_json_round_trip_including_declared_empty_stream(self):
        r = synthetic.generate(sequences=2, seconds=0.35)
        r["events"] = [p for p in reversed(r["events"]) if p["stream"] != "imu"]
        r["events"][0]["flags"] = ["suspect"]
        for kind in ("csv", "json"):
            with self.subTest(kind=kind):
                text = core.dumps(r, kind)
                decoded = core.loads("\ufeff" + text.replace("\n", "\r\n"), kind)
                self.assertEqual(r, decoded)
                self.assertEqual(core.events(r), core.events(decoded))
                self.assertEqual(core.align(r), core.align(decoded))
                self.assertEqual(text, core.dumps(decoded, kind))

    def test_duplicate_numbers_nonfinite_and_malformed_json(self):
        text = core.dumps(_record(_encoder(0, 0)))
        corrupt = [
            text.replace('"x":0', f'"x":{token}')
            for token in ("NaN", "Infinity", "-Infinity", "1e999", "1e-999", "true", "null", "[]", '"2"')
        ]
        corrupt.extend((
            text.replace('"n":0', '"n":1,"n":0'),
            text.replace('"x":0', '"x":1,"\\u0078":0'),
            text.replace('"n":0', '"n":0.0'),
            "[]", "null", "{", "[" * 2000 + "]" * 2000,
            "[" * (core.MAX_EVENTS + 2),
        ))
        for bad in corrupt:
            with self.subTest(source=bad[:80]), self.assertRaises(ValueError):
                core.loads(bad)

    def test_csv_columns_metadata_numbers_and_untrusted_strings(self):
        header, first, second = core.dumps(_record(_encoder(0, 0), _encoder(1, 50)), "csv").splitlines()
        for bad in (
            first + ",extra", first[:-1], second.replace("local", "other"),
            second.replace("import", "synthetic"), second.replace(",A,", ",=1+1,"),
            second.replace(",1,50000000,", ",true,50000000,"),
            second.replace(",1,50000000,", ",1.0,50000000,"),
            second.replace(",1,50000000,", ",-1,50000000,"),
            second.replace(",0.25,", ',"{""x"":1}",'),
            second.replace(",0.25,", ",-1e-9999,"),
            second.replace(",0.25,", ",1e3000,"), second.replace(",0.25,", ",+0.25,"),
            second.replace(",0.25,", ',"bad'), "x" * 4097,
        ):
            with self.subTest(row=bad[:150]), self.assertRaises(ValueError):
                core.loads("\n".join([header, first, bad]), "csv")
        with self.assertRaises(ValueError):
            core.loads(header.replace("x,y", "y,x") + "\n" + first, "csv")

    def test_profile_fields_and_raw_identifiers(self):
        for key, value in (
            ("seq", "../sample"), ("seq", "foo\n"), ("seq", "x" * 65),
            ("stream", ["encoder"]), ("stream", "unknown"),
            ("n", -1), ("n", 2**32), ("n", True), ("source_ns", 2**53),
            ("received_ns", False), ("flags", ["gap"]), ("flags", ["invalid", "suspect"]),
            ("values", {"x": 0}), ("extra", "unknown"),
        ):
            p = _encoder(0, 0)
            p[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                core.validate(_record(p))
        for key, value in (
            ("frame", "base_link"), ("units", {"x": "cm"}), ("drift_ppm", 10_001),
            ("clock", "bad/clock"), ("origin_ns", False), ("device", "invalid device name"),
        ):
            r = _record(_encoder(0, 0))
            r["streams"]["encoder"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                core.validate(r)

    def test_inconsistent_shared_clock_and_bad_previews(self):
        r = synthetic.generate(sequences=1, seconds=0.1)
        r["streams"]["imu"]["clock"] = r["streams"]["encoder"]["clock"]
        with self.assertRaisesRegex(ValueError, "clock domain"):
            core.validate(r)
        r["streams"]["imu"]["clock"] = "local.imu"
        values = next(p["values"] for p in r["events"] if p["stream"] == "vision")
        for image in (None, "", "a" * 1023 + "=", "!" * 1024, "x" * 1025):
            values["gray8"] = image
            with self.subTest(image=type(image)), self.assertRaises(ValueError):
                core.validate(r)
        del values["gray8"]
        core.validate(r)
        values = next(p["values"] for p in r["events"] if p["stream"] == "telemetry")
        values["battery"] = 100.01
        with self.assertRaisesRegex(ValueError, "percentage"):
            core.validate(r)

    def test_resource_caps_and_unknown_kind(self):
        r = _record(_encoder(0, 0), _encoder(1, 50))
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            core.loads("\ud800")
        with patch.object(core, "MAX_TEXT_BYTES", 3):
            with self.assertRaisesRegex(ValueError, "UTF-8"):
                core.loads("汉字")
            with self.assertRaisesRegex(ValueError, "UTF-8"):
                core.dumps(r)
        with patch.object(core, "MAX_EVENTS", 1), self.assertRaises(ValueError):
            core.validate(r)
        with self.assertRaises(ValueError):
            core.dumps(r, "yaml")
        with self.assertRaises(ValueError):
            core.loads("test", "yaml")


class SimulationTests(unittest.TestCase):
    def test_seed_and_first_episode_remain_reproducible(self):
        one = synthetic.generate(seed=42, sequences=1, seconds=0.5)
        two = synthetic.generate(seed=42, sequences=2, seconds=0.5)
        other = synthetic.generate(seed=43, sequences=1, seconds=0.5)
        self.assertEqual(one["events"], [p for p in two["events"] if p["seq"] == "S001"])
        self.assertNotEqual(one["events"][0]["values"], other["events"][0]["values"])
        self.assertEqual(len(core.align(two)), 22)
        self.assertEqual(one["source"], "synthetic")
        for kwargs in (
            {"seed": True}, {"seed": 2**63}, {"seconds": 0},
            {"seconds": float("nan")}, {"sequences": 0}, {"sequences": 500, "seconds": 60},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                synthetic.generate(**kwargs)

    def test_image_pixels_reproduce_world_centroid(self):
        r = synthetic.generate(seed=1, sequences=1, seconds=1)
        images = [p["values"] for p in r["events"] if p["stream"] == "vision"]
        self.assertEqual(len(images), 11)
        for image in images:
            pixels = base64.b64decode(image["gray8"], validate=True)
            self.assertEqual(len(pixels), 32 * 24)
            w = [
                value - (20 if i % 4 == 0 or i // 32 % 4 == 0 else 9)
                for i, value in enumerate(pixels)
            ]
            self.assertGreater(sum(w), 0)
            u = sum(i % 32 * p for i, p in enumerate(w)) / sum(w)
            v = sum(i // 32 * p for i, p in enumerate(w)) / sum(w)
            self.assertAlmostEqual((u - 15.5) / 10, image["cx"], places=6)
            self.assertAlmostEqual((11.5 - v) / 10, image["cy"], places=6)

    def test_all_modalities_respect_receive_time_and_expiration(self):
        r = synthetic.generate(sequences=2, seconds=5)
        by_key = {}
        for p in core.events(r):
            by_key.setdefault((p["seq"], p["stream"]), []).append(p)
        flags = set()
        for frame in core.align(r):
            flags.update(f.split(":")[0] for f in frame["flags"])
            for stream, limit in core.TTL_NS.items():
                candidates = [
                    p for p in by_key[frame["seq"], stream] if p["received_ns"] <= frame["t_ns"]
                ]
                newest = max(candidates, key=lambda p: p["t_ns"], default=None)
                age = None if newest is None else frame["t_ns"] - newest["t_ns"]
                self.assertEqual(frame["ages_ns"][stream], age)
                if newest is None or age > limit or "invalid" in newest["flags"]:
                    self.assertIsNone(frame["latest_n"][stream])
                    for field in core.UNITS[stream]:
                        self.assertIsNone(frame["values"][field])
                    if stream == "vision":
                        self.assertIsNone(frame["gray8"])
                else:
                    self.assertEqual(frame["latest_n"][stream], newest["n"])
                    for field in core.UNITS[stream]:
                        self.assertEqual(frame["values"][field], newest["values"][field])
                    if stream == "vision":
                        self.assertEqual(frame["gray8"], newest["values"]["gray8"])
        self.assertEqual(flags, {"missing", "stale", "gap", "late", "suspect", "invalid"})


class ReplayTests(unittest.TestCase):
    def test_deadlines_catch_up_after_processing_and_restart_between_sequences(self):
        current = 5.0
        delays = []

        def sleep(seconds):
            nonlocal current
            delays.append(seconds)
            current += seconds

        packets = core.events(_record(
            _encoder(0, 100), _encoder(1, 200), _encoder(2, 300), _encoder(3, 400),
            _encoder(0, 800, seq="B"), _encoder(1, 900, seq="B"),
        ))
        player = core.replay(packets, speed=2, clock=lambda: current, sleep=sleep)
        self.assertEqual(next(player), packets[0])
        current += 0.030
        self.assertEqual(next(player), packets[1])
        current += 0.070
        self.assertEqual(list(player), packets[2:])
        self.assertEqual(len(delays), 3)
        for actual, expected in zip(delays, (0.020, 0.030, 0.050)):
            self.assertAlmostEqual(actual, expected)

    def test_immediate_and_cancelled_playback_have_no_extra_work(self):
        def unexpected(*_):
            self.fail("Playback should not wait or sample the clock")

        events = core.events(_record(_encoder(0, 0), _encoder(1, 10)))
        self.assertEqual(list(core.replay(events, 0, clock=unexpected, sleep=unexpected)), events)
        player = core.replay(events, sleep=unexpected)
        self.assertEqual(next(player), events[0])
        player.close()
        self.assertEqual(list(player), [])
        self.assertEqual(next(core.replay(events[1:], 0)), events[1])

    def test_bad_speed_order_and_repeated_sequence_are_rejected(self):
        packets = core.events(_record(_encoder(0, 0), _encoder(1, 10), _encoder(0, 0, seq="B")))
        for speed in (float("nan"), float("inf"), -1, True, "1", 1e-30):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                list(core.replay(packets, speed))
        for bad in (packets[1::-1], packets + packets[:1], [None], [{"seq": "A", "t_ns": -1}]):
            with self.assertRaises(ValueError):
                list(core.replay(bad, 0))


if __name__ == "__main__":
    unittest.main()
