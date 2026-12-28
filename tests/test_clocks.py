"""Clock decision tests, including a reference LP independent of the solver."""

from __future__ import annotations

import hashlib
import json
import math
import random
import unittest
from copy import deepcopy
from fractions import Fraction
from itertools import combinations

from kinet import clocks, core, synthetic

NS = 1_000_000_000
MS = 1_000_000
BASE = 10 * MS


def record(kind, received, **fields):
    return {"kind": kind, "device": "d", "clock": "sync", "epoch": 0,
            "received_ns": received, "ordinal": 0, **fields}


def event(n, time, delay=0, **fields):
    return {**record("event", time + delay, n=n, source_ns=time, stream="encoder"), **fields}


def tick(t, **fields):
    return {**record("tick", t, stream="encoder"), **fields}


def anchors(u=0):
    return [record("anchor", t + 2*MS, id=f"A{i}", source_ns=t,
                   reference_ns=t, uncertainty_ns=u) for i, t in
            enumerate((BASE, BASE + NS // 2, BASE + NS))]


def initialized(u=0):
    cal = clocks.Calibrator(tolerance_ppm=0)
    for row in anchors(u):
        cal.push(row)
    return cal


def reference_bounds(evidence, source, ppm):
    """Brute force all pairs of boundary lines in absolute coordinates."""
    low, high = Fraction(10**6, 10**6 + ppm), Fraction(10**6, 10**6 - ppm)
    limits = [(r["source_ns"], max(0, r["reference_ns"] - r["uncertainty_ns"]),
               min(r["received_ns"], r["reference_ns"] + r["uncertainty_ns"]))
              for r in evidence]
    lines = [(x, y) for x, left, right in limits for y in (left, right)]
    pairs = {(a, y - a*x) for a in (low, high) for x, y in lines}
    for (s, h), (t, g) in combinations(lines, 2):
        if s != t:
            a = Fraction(g - h, t - s)
            if low <= a <= high:
                pairs.add((a, h - a*s))
    valid = [(a, b) for a, b in pairs if all(l <= a*x+b <= r for x, l, r in limits)]
    y = [a*source+b for a, b in valid]
    return math.floor(min(y)), math.ceil(max(y)), min(a for a, b in valid), max(a for a, b in valid)


def reseal(snapshot):
    body = {k: v for k, v in snapshot.items() if k != "sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {**body, "sha256": hashlib.sha256(raw).hexdigest()}


class IntervalTests(unittest.TestCase):
    def test_independent_vertices_with_large_counter_and_delayed_anchors(self):
        rng = random.Random(104)
        for run in range(18):
            ppm = rng.choice([-500, -250, -1, 0, 1, 250, 500])
            origin = 2**53 - 10*NS - run
            evidence = []
            for i in range(8):
                t = (i + 1) * NS // 2
                u = rng.randrange(10_000, 150_000)
                evidence.append(record("anchor", 5*NS+i, id=f"B{i}", uncertainty_ns=u,
                                       source_ns=origin + t*(10**6 + ppm)//10**6,
                                       reference_ns=t+rng.randint(-u, u)))
            rng.shuffle(evidence)
            for i, row in enumerate(evidence):
                row["received_ns"] = 5*NS+i
            t = rng.choice([250*MS, 2*NS, 4500*MS])
            source = origin + t*(10**6 + ppm)//10**6
            trial = event(0, 5*NS+10, source_ns=source)
            result = list(clocks.run(evidence + [trial]))[-1]
            lo, hi, amin, amax = reference_bounds(evidence, source, 500)
            self.assertEqual((result["lo_ns"], result["hi_ns"]), (lo, hi))
            self.assertEqual([Fraction(*a) for a in result["slope_range"]], [amin, amax])
            self.assertEqual(result["estimate_ns"], (lo + hi) // 2)
            self.assertLessEqual(lo, t)
            self.assertGreaterEqual(hi, t)
            self.assertLessEqual(result["drift_range_ppm"][0], ppm)
            self.assertGreaterEqual(result["drift_range_ppm"][1], ppm)

    def test_qualification_boundaries(self):
        t = BASE + 3*NS
        cal = initialized()
        self.assertEqual(cal.push(event(0, t))["state"], "qualified")
        self.assertEqual(cal.push(event(1, t+1))["reason"], "stale_anchor")
        cal = initialized(MS)
        self.assertEqual(cal.push(event(0, 2*NS))["width_ns"], 2*MS)
        self.assertEqual(cal.push(event(1, 2*NS+1))["state"], "qualified")
        self.assertEqual(initialized(MS+1).push(event(0, 2*NS))["reason"], "wide_interval")
        rows = anchors()
        rows[-1]["source_ns"] -= 1
        rows[-1]["reference_ns"] -= 1
        self.assertEqual(list(clocks.run(rows))[-1]["reason"], "short_span")
        rows[-1].update(source_ns=BASE+NS//2, reference_ns=BASE+NS//2)
        self.assertEqual(list(clocks.run(rows))[-1]["reason"], "insufficient_anchors")

    def test_no_anchor_missing_source_and_impossible_capture(self):
        first = next(clocks.run([event(0, 99)]))
        self.assertEqual(first["reason"], "no_anchor")
        self.assertIsNone(first["estimate_ns"])
        cal = initialized()
        self.assertEqual(cal.push(event(0, 2*NS, source_ns=None))["reason"], "missing_source")
        self.assertEqual(cal.push(event(1, 2*NS+10, delay=-1))["reason"], "impossible_capture")
        self.assertEqual(cal.push(event(2, 2*NS+20))["reason"], "isolated")

    def test_equal_receipt_uses_only_earlier_ordinals(self):
        rows = anchors()
        at = rows[-1]["received_ns"]
        before = event(0, at, ordinal=1)
        rows[-1]["ordinal"] = 2
        after = event(1, at+1, ordinal=3)
        out = list(clocks.run([*rows[:2], before, rows[-1], after]))
        self.assertEqual(out[2]["anchor_ids"], ["A0", "A1"])
        self.assertEqual(out[2]["state"], "provisional")
        self.assertEqual(out[-1]["state"], "qualified")
        with self.assertRaises(ValueError):
            list(clocks.run([rows[-1], before]))

    def test_anchor_conflict_clears_hold_until_explicit_reset(self):
        cal = initialized()
        cal.push(event(0, 2*NS))
        self.assertEqual(cal.push(tick(2*NS+1))["n"], 0)
        bad = record("anchor", 2*NS+2, source_ns=2*NS-1, reference_ns=2*NS,
                     uncertainty_ns=0, id="fault")
        self.assertEqual(cal.push(bad)["reason"], "anchor_conflict")
        self.assertIsNone(cal.push(tick(2*NS+3))["n"])
        self.assertEqual(cal.push({**bad, "received_ns": 2*NS+4})["reason"], "isolated")
        with self.assertRaises(ValueError):
            cal.push(event(1, 2*NS+5, epoch=1))
        reset = cal.push(record("reset", 2*NS+5, epoch=1))
        self.assertTrue(reset["previous"]["encoder"]["tail_unknown"])
        self.assertEqual(cal.push(event(2, 2*NS+6))["reason"], "retired_epoch")
        self.assertIsNone(cal.push(tick(2*NS+7))["n"])
        self.assertEqual(cal.push(event(0, 2*NS+8, epoch=1))["reason"], "no_anchor")

    def test_separate_device_clock_domains_and_no_future_refit(self):
        cal = initialized()
        t = 2 * NS
        original = cal.push(event(0, t))
        for i, key in enumerate(("clock", "device")):
            self.assertEqual(cal.push(event(0, t+i+1, **{key: "other"}))["state"], "unknown")
        for i in range(10):
            s = t + i + 3
            cal.push(record("anchor", s, source_ns=s, reference_ns=s, uncertainty_ns=0, id=f"R{i}"))
        restored = clocks.Calibrator.restore(cal.snapshot())
        held = restored.push(tick(t + 20))
        self.assertEqual(held["anchor_ids"], original["anchor_ids"])
        self.assertEqual(held["revision"], original["revision"])
        current = restored.push(event(1, t+21))
        self.assertEqual(current["anchor_ids"], [f"R{i}" for i in range(2, 10)])
        self.assertEqual(current["state"], "provisional")


class ReplayTests(unittest.TestCase):
    def test_latest_possible_capture_and_earliest_expiry_are_inclusive(self):
        cal = initialized(100)
        t = 2*NS
        arrival = cal.push(event(0, t, delay=20))
        self.assertEqual((arrival["lo_ns"], arrival["hi_ns"]), (t-100, t+100))
        self.assertEqual(cal.push(tick(t+99))["reason"], "waiting")
        self.assertEqual(cal.push(tick(t+100))["n"], 0)
        end = t - 100 + 60*MS
        self.assertEqual(cal.push(tick(end))["n"], 0)
        stale = cal.push(tick(end+1))
        self.assertEqual(stale["reason"], "stale")
        self.assertIsNone(stale["n"])

    def test_late_gap_and_explicit_final_counter(self):
        cal = initialized()
        t = 2*NS
        cal.push(event(0, t))
        self.assertIn("gap", cal.push(event(4, t+4))["flags"])
        first = cal.push(tick(t+5))
        self.assertEqual(first["n"], 4)
        self.assertIn("late", cal.push(event(2, t+2, delay=5))["flags"])
        held = cal.push(tick(t+8))
        self.assertEqual(held["n"], 4)
        self.assertIn("late", held["flags"])
        self.assertNotIn("late", cal.push(tick(t+9))["flags"])
        close = cal.push(record("close", t+10, stream="encoder", recorder_drops=1, last_n=6))
        self.assertEqual(close["holes"], [[1, 2], [3, 4], [5, 7]])
        self.assertEqual(close["unresolved"], 4)
        self.assertEqual(close["recorder_drops"], 1)
        self.assertFalse(close["tail_unknown"])
        with self.assertRaises(ValueError):
            cal.push(tick(t+11))

    def test_late_packet_cannot_reverse_time_across_missing_timestamp(self):
        rows = [event(0, 100), event(2, 200, source_ns=None), event(4, 400),
                event(1, 500, source_ns=401)]
        decision = list(clocks.run(rows))[-1]
        self.assertEqual(decision["reason"], "clock_reversal")
        self.assertIn("late", decision["flags"])
        self.assertEqual(decision["state"], "unknown")

    def test_untrusted_raw_quality_preserves_clock_and_withholds_sample(self):
        cal = initialized()
        for i, flag in enumerate(("invalid", "suspect")):
            t = 2*NS + i*MS
            out = cal.push(event(i, t, source_flags=[flag]))
            self.assertEqual(out["state"], "qualified")
            self.assertIn(flag, out["flags"])
            decision = cal.push(tick(t + 1))
            self.assertIsNone(decision["n"])
            self.assertIn(flag, decision["flags"])

    def test_gap_buffer_and_packet_limit_fail_without_committing(self):
        cal = clocks.Calibrator()
        for i in range(clocks.MAX_GAPS):
            cal.push(event(i*2+1, i))
        before = cal.snapshot()
        with self.assertRaises(ValueError):
            cal.push(event(2*clocks.MAX_GAPS+1, clocks.MAX_GAPS))
        self.assertEqual(cal.snapshot(), before)
        cal = initialized(MS)
        for i in range(clocks.MAX_PENDING):
            cal.push(event(i, 2*NS+i))
        before = cal.snapshot()
        with self.assertRaises(ValueError):
            cal.push(event(clocks.MAX_PENDING, 2*NS+clocks.MAX_PENDING))
        self.assertEqual(cal.snapshot(), before)
        self.assertEqual(clocks.Calibrator.restore(before).push(tick(2*NS+2*MS))["n"],
                         clocks.MAX_PENDING-1)

    def test_malformed_record_or_duplicate_is_transactional(self):
        cal = initialized()
        t = 2 * NS
        cal.push(event(0, t))
        prior = cal.snapshot()
        for bad in [
            None, [], {}, event(0, t+2), event(1, t), event(1, t-1), event(1, t+1, extra=1),
            event(1, t+1, source_ns=True), event(1, t+1, device="../local"),
            event(1, t+1, source_ns=2**53), event(1, t+1, epoch="A"),
            event(1, t+1, source_flags=["late"]), tick(t+1, stream="other"),
            record("reset", t+1, epoch=2), {**anchors()[0], "received_ns": t+1},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cal.push(bad)
            self.assertEqual(cal.snapshot(), prior)
        self.assertEqual(cal.push(event(1, t+2))["state"], "qualified")
        for bad in (True, 1.5, -1, 10_001):
            with self.assertRaises(ValueError):
                clocks.Calibrator(tolerance_ppm=bad)


class CheckpointTests(unittest.TestCase):
    def test_every_scenario_resumes_identical_decisions(self):
        for scenario in clocks.SCENARIOS:
            records = clocks.demo(scenario)
            expected = list(clocks.run(records))
            cal = clocks.Calibrator()
            for i, row in enumerate(records):
                if i % 31 == 0:
                    checkpoint = json.loads(json.dumps(cal.snapshot(prefix_sha256="d" * 64)))
                    cal = clocks.Calibrator.restore(checkpoint, expected_prefix_sha256="d" * 64)
                self.assertEqual(cal.push(row), expected[i], (scenario, i))
            self.assertEqual(clocks.Calibrator.restore(cal.snapshot()).snapshot(), cal.snapshot())

    def test_checkpoint_integrity_and_reconstructed_evidence(self):
        cal = initialized()
        cal.push(event(0, 2*NS))
        state = cal.snapshot(prefix_sha256="a" * 64)
        with self.assertRaises(ValueError):
            clocks.Calibrator.restore(state, expected_prefix_sha256="0" * 64)
        with self.assertRaises(ValueError):
            clocks.Calibrator.restore({**state, "cursor": [0, 0]})
        for mutate in [
            lambda d: d.update(epoch=1),
            lambda d: d.update(revision=45),
            lambda d: d["streams"]["encoder"].update(floor=5),
            lambda d: d["streams"]["encoder"].update(gaps=[[1, 2, 3, 4]]),
            lambda d: d["streams"]["encoder"]["pending"][0].update(estimate_ns=42),
            lambda d: d["streams"]["encoder"]["pending"][0].update(_evidence=[]),
        ]:
            altered = deepcopy(state)
            mutate(altered["domains"][0])
            with self.assertRaises(ValueError):
                clocks.Calibrator.restore(reseal(altered))
        self.assertEqual(cal.snapshot(prefix_sha256="a" * 64), state)

    def test_no_aliasing_of_inputs_outputs_or_checkpoints(self):
        cal = initialized()
        row = event(0, 2*NS)
        out = cal.push(row)
        snapshot = cal.snapshot()
        restored = clocks.Calibrator.restore(snapshot)
        row["n"] = 999
        out["anchor_ids"].clear()
        out["flags"].append("bad")
        snapshot["domains"][0]["streams"]["encoder"]["pending"].clear()
        held = restored.push(tick(2*NS+10))
        self.assertEqual(held["n"], 0)
        self.assertEqual(held["anchor_ids"], ["A0", "A1", "A2"])
        self.assertEqual(held["flags"], [])
        self.assertEqual(held, cal.push(tick(2*NS+10)))

    def test_domain_limit_and_constant_history(self):
        cal = clocks.Calibrator()
        for i in range(clocks.MAX_DOMAINS):
            cal.push(event(0, i, clock=f"c{i}"))
        with self.assertRaises(ValueError):
            cal.push(event(0, 100, clock="excess"))
        cal = initialized()
        for i in range(1_000):
            t = 2 * NS + i * 100_000
            cal.push(event(i, t))
        self.assertEqual(len(cal.snapshot()["domains"][0]["streams"]["encoder"]["pending"]), 1)


class IntegrationTests(unittest.TestCase):
    def test_raw_kinet_bridge_uses_external_evidence_only(self):
        rec = synthetic.generate(sequences=1, seconds=3)
        original = core.dumps(rec)
        evidence = []
        for i in range(4):
            for stream, meta in sorted(rec["streams"].items()):
                t = i * NS // 2
                s = meta["origin_ns"] + t * (10**6 + meta["drift_ppm"]) // 10**6
                evidence.append(record("anchor", t+MS, device=meta["device"], clock=meta["clock"],
                                       ordinal=len(evidence), id=f"A{i}", source_ns=s,
                                       reference_ns=t, uncertainty_ns=1))
        at = 2*NS + 10*MS
        rows = list(clocks.from_recording(rec, evidence, seq="S001", ticks=[0, at]))
        self.assertTrue(all("origin_ns" not in r and "drift_ppm" not in r and "values" not in r
                            for r in rows))
        selected = {r["stream"]: r["n"] for r in clocks.run(rows)
                    if r["kind"] == "tick" and r["received_ns"] == at}
        target = {}
        for packet in core.events(rec):
            s = packet["stream"]
            if (packet["received_ns"] <= at and at - core.TTL_NS[s] <= packet["t_ns"] <= at
                    and "invalid" not in packet["flags"] and "suspect" not in packet["flags"]):
                target[s] = max(target.get(s, -1), packet["n"])
        self.assertEqual(clocks.TTL_NS, core.TTL_NS)
        self.assertEqual(selected, target)
        no_evidence = clocks.from_recording(rec, [], seq="S001")
        self.assertTrue(all(r["state"] == "unknown" for r in clocks.run(no_evidence)))
        self.assertEqual(core.dumps(rec), original)
        for bad in (
            clocks.from_recording(rec, evidence, seq="absent"),
            clocks.from_recording(rec, reversed(evidence), seq="S001"),
            clocks.from_recording(rec, [], seq="S001", ticks=[0, 0]),
            clocks.from_recording(rec, anchors(), seq="S001"),
        ):
            with self.assertRaises(ValueError):
                list(bad)

    def test_prefix_does_not_depend_on_future_records(self):
        inputs = clocks.demo("outlier")
        cutoff = next(i for i, row in enumerate(inputs)
                      if row["kind"] == "anchor" and row["id"] == "A08")
        output = list(clocks.run(inputs))
        self.assertEqual(output[:cutoff], list(clocks.run(inputs[:cutoff])))
        inputs[cutoff]["reference_ns"] -= 50*MS
        corrected = list(clocks.run(inputs))
        self.assertEqual(output[:cutoff], corrected[:cutoff])
        self.assertNotEqual(output[cutoff]["state"], corrected[cutoff]["state"])

        def source():
            yield inputs[0]
            raise AssertionError("Read beyond the requested prefix")

        self.assertEqual(next(clocks.run(source())), output[0])

    def test_timing_lab_uses_truth_only_after_run(self):
        for name in clocks.SCENARIOS:
            inputs = clocks.demo(name, -250, seed=7)
            expected = list(clocks.run(inputs))
            lab = clocks.experiment(name, -250, seed=7)
            self.assertEqual(inputs, lab["records"])
            self.assertEqual(lab["decisions"], expected)
            self.assertEqual(set(lab["truth_ns"]), {r["ordinal"] for r in inputs if r["kind"] == "event"})
            self.assertTrue(all("truth_ns" not in r for r in inputs + expected))
            self.assertEqual(lab["metrics"]["events"], len(lab["truth_ns"]))
            lab["truth_ns"].clear()
            self.assertEqual(lab["decisions"], expected)
            self.assertEqual(list(clocks.run(lab["records"])), expected)
        with self.assertRaises(ValueError):
            clocks.demo("unsupported")
        with self.assertRaises(ValueError):
            clocks.demo(drift_ppm=501)

    def test_benchmark_reconciles_truth_and_anomalies(self):
        results = clocks.benchmark()
        self.assertEqual(len(results["cases"]), 10)
        json.dumps(results, allow_nan=False)
        for case in results["cases"]:
            lab = clocks.experiment(case["scenario"], case["drift_ppm"])
            self.assertEqual(lab["metrics"], case)
            errors = []
            for row in lab["decisions"]:
                if row["kind"] != "event" or row["state"] != "qualified":
                    continue
                truth = (row["n"] + 120 * row["epoch"]) * 50*MS
                self.assertEqual(truth, lab["truth_ns"][row["ordinal"]])
                self.assertLessEqual(row["lo_ns"], truth)
                self.assertGreaterEqual(row["hi_ns"], truth)
                errors.append(abs(truth - row["estimate_ns"]))
            self.assertEqual(case["qualified"], len(errors))
            self.assertEqual(case["p95_abs_error_ns"],
                             sorted(errors)[math.ceil(0.95*len(errors))-1] if errors else None)
            self.assertEqual(case["coverage"], 1.0 if errors else None)
            if case["scenario"] == "clean":
                warm = case["after_2s"]
                self.assertEqual(warm["events"], 201)
                self.assertGreaterEqual(warm["qualified_fraction"], .95)
                self.assertLessEqual(warm["p95_abs_error_ns"], MS)
                self.assertEqual(warm["coverage"], 1)
        cases = {r["scenario"]: r for r in results["cases"]}
        self.assertEqual(cases["none"]["unknown"], 241)
        self.assertEqual(cases["single"]["provisional"], 241)
        self.assertEqual(cases["outage"]["after_2s"]["provisional"], 60)
        self.assertEqual(cases["outlier"]["anomalies"]["anchor_conflict"], 1)
        self.assertEqual(cases["reversal"]["anomalies"]["clock_reversal"], 1)
        self.assertEqual(cases["reorder"]["anomalies"], {
            "gap": 5, "late": 3, "missing_source": 1, "unresolved": 2, "recorder_drops": 1,
        })
        for name in ("reset", "reversal", "outlier", "outage"):
            self.assertGreater(cases[name]["recovery"]["delay_ns"], 0)
