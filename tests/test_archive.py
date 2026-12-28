"""Archive acceptance tests on controlled fixtures inside the project scratch directory."""

import copy
import errno
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

from kinet import archive, archive_store as store, core, synthetic

MS = 1_000_000
END = 2**63 - 1


def pulse(n, ms, received=None):
    return {
        "seq": "A", "stream": "encoder", "n": n,
        "source_ns": ms * MS, "received_ns": (received if received is not None else ms) * MS,
        "values": {"x": n, "y": -n, "vx": 0.5, "vy": 1}, "flags": [],
    }


def fixture():
    # A deliberately late packet crosses two time boundaries and a block boundary.
    return {
        "schema": core.SCHEMA, "source": "import",
        "streams": {"encoder": {
            "device": "p1", "clock": "encoder.local", "origin_ns": 0, "drift_ppm": 0,
            "units": {"x": "m", "y": "m", "vx": "m/s", "vy": "m/s"}, "frame": "world_xy",
        }},
        "events": [pulse(0, 0), pulse(2, 70), pulse(1, 30, 145), pulse(3, 200)],
    }


def tree(root):
    return {f.name: f.read_bytes() for f in root.iterdir() if f.is_file()}


def records(root):
    return [json.loads(row)["record"] for row in (root / store.LOG).read_bytes().splitlines()]


def pulses(dest, *, codec="zlib"):
    r = fixture()
    receipts = []
    with archive.Writer(dest, codec=codec) as writer:
        writer.begin("trial", r["source"], r["streams"])
        for event in r["events"]:
            writer.append(event)
            receipts.append(writer.flush())
        writer.end()
    return receipts


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        parent = root / ".work" / "capture"
        self.assertTrue(parent.resolve().is_relative_to(root))
        parent.mkdir(parents=True, exist_ok=True)
        case = tempfile.TemporaryDirectory(dir=parent, prefix="Kinet archive ")
        self.root = Path(case.name)
        self.assertEqual(self.root.resolve().parent, parent.resolve())
        self.addCleanup(case.cleanup)
        self.path = self.root / "recording \u6863\u6848"
        self.out = self.root / "recovered"

    def test_online_complete_cutoffs_and_unknown(self):
        r = fixture()
        gate = archive.DeliveryGate("run", "A", "m", r["streams"])
        r["streams"].clear()
        self.assertIsNone(gate.watermark)
        self.assertEqual(gate.advance(0, [(None, object())]), [])
        a, b, c, d = r["events"]
        with self.assertRaisesRegex(ValueError, "predictor_visible_ns"):
            gate.advance(100*MS, [(100*MS, a), (101*MS, object())])
        self.assertEqual(gate.watermark, 0)
        result = gate.advance(100*MS, [(100*MS, b), (100*MS, a), (100*MS, b)])
        self.assertEqual([p["n"] for p in result], [0, 2])
        self.assertEqual(result[1]["flags"], ["gap"])
        result[0]["units"].clear()
        self.assertEqual(gate.advance(100*MS, [(100*MS, a)]), [])
        with self.assertRaises(ValueError):
            gate.advance(200*MS, [(150*MS, c), (99*MS, a)])
        with self.assertRaises(ValueError):
            gate.advance(200*MS, [(140*MS, c)])
        self.assertEqual(gate.watermark, 100*MS)
        late = gate.advance(150*MS, [(150*MS, c)])[0]
        self.assertEqual(late["flags"], ["late"])
        self.assertTrue(late["units"])
        self.assertEqual(gate.advance(250*MS, []), [])
        with self.assertRaises(ValueError):
            gate.advance(300*MS, [(240*MS, d)])
        with self.assertRaises(ValueError):
            gate.advance(249*MS, [])
        self.assertEqual(len(gate.advance(300*MS, [(300*MS, d)])), 1)

    def test_online_clock_cut_and_offline_parity(self):
        r = fixture()
        gate = archive.DeliveryGate("run", "A", "m", r["streams"])
        gate.advance(100*MS, [(100*MS, r["events"][1])])
        for wrong in (pulse(1, 80, 101), pulse(3, 60, 101), pulse(2, 69, 101),
                      dict(pulse(1, 10, 101), seq="other")):
            with self.assertRaises(ValueError):
                gate.advance(200*MS, [(110*MS, wrong)])
        self.assertEqual(gate.watermark, 100*MS)
        r = synthetic.generate(seed=198, seconds=2, sequences=1)
        gate = archive.DeliveryGate("run", "S001", "m", r["streams"])
        archive.create(self.path, [("run", r)])
        rows = [(p["received_ns"] + (p["n"] % 3)*50*MS, p) for p in r["events"]]
        log = [dict(stream=p["stream"], n=p["n"], predictor_visible_ns=t) for t, p in rows]
        q = archive.visibility_queue(self.path, "run", "S001", "m", log)
        for t in (500*MS, 1000*MS, 1300*MS, 3000*MS):
            prior = gate.watermark
            online = gate.advance(t, [(ts, p) for ts, p in rows if ts <= t])
            offline = list(archive.replay_predictor(self.path, "run", "S001", 0, END,
                                                    predictor="m", queue=q, as_of_ns=t, after_ns=prior))
            self.assertEqual(online, offline)

    def test_predictor_watermark_retry_and_hidden_gap(self):
        r = fixture()
        r["events"] = [pulse(0, 980, 983), pulse(1, 990, 992), pulse(2, 995, 996), pulse(3, 997, 998)]
        archive.create(self.path, [("trial", r)], block_events=1)
        events = [dict(stream="encoder", n=i, predictor_visible_ns=t*MS if t else None)
                  for i, t in enumerate((985, 1008, 1000, None))]
        args = self.path, "trial", "A"
        before = tree(self.path)
        q = archive.visibility_queue(*args, "model", events + [events[0]])
        self.assertEqual(len(q["deliveries"]), 4)

        def show(t, **kwargs):
            return list(archive.replay_predictor(*args, 0, END, predictor="model", queue=q,
                                                as_of_ns=t*MS, **kwargs))
        self.assertEqual(show(984), [])
        first = show(1000)
        self.assertEqual([p["n"] for p in first], [0, 2])
        self.assertEqual(first[1]["flags"], ["gap"])
        self.assertEqual(first, show(1000, indexed=False))
        second = show(1008, after_ns=1000*MS)
        self.assertEqual([p["n"] for p in second], [1])
        self.assertEqual(second[0]["flags"], ["late"])
        self.assertEqual(second[0]["received_ns"], 992*MS)
        self.assertEqual(second[0]["predictor_visible_ns"], 1008*MS)
        self.assertEqual(first + second, show(2000))
        self.assertEqual(show(1000, after_ns=1000*MS), [])
        delays = []
        list(core.replay(first + second, timeline="predictor", clock=lambda: 0, sleep=delays.append))
        self.assertEqual(delays, [0.015, 0.023])
        q["deliveries"].pop(1)
        self.assertEqual(first, show(1000))
        self.assertEqual(tree(self.path), before)

    def test_predictor_fail_closed(self):
        pulses(self.path)
        args = self.path, "trial", "A"
        a = dict(stream="encoder", n=0, predictor_visible_ns=0)
        b = dict(stream="encoder", n=1, predictor_visible_ns=145*MS)
        q = archive.visibility_queue(*args, "model", [a, b])
        for wrong in (dict(b, n=True), dict(b, n=99), dict(b, predictor_visible_ns=144*MS),
                      dict(b, predictor_visible_ns=False), dict(b, n=0), dict(b, extra=1)):
            with self.assertRaises(ValueError):
                archive.visibility_queue(*args, "model", [a, wrong])
            with self.assertRaises(ValueError):
                next(archive.replay_predictor(*args, 0, END, predictor="model", as_of_ns=END,
                                             queue=dict(q, deliveries=[a, wrong])))
        for patch in (dict(source_id="0"*64), dict(schema="kinet.visibility/2"),
                      dict(run_id="other"), dict(seq="B"), dict(predictor="other")):
            with self.assertRaises(ValueError):
                next(archive.replay_predictor(*args, 0, END, predictor="model",
                                             as_of_ns=END, queue=dict(q, **patch)))

    def test_visible_late_boundary_and_fallback(self):
        pulses(self.path)
        for indexed in (True, False):
            def window(start, end, cutoff):
                return list(archive.replay_window(self.path, "trial", "A", start*MS, end*MS,
                                                  as_of_ns=cutoff*MS, indexed=indexed))
            self.assertEqual([p["n"] for p in window(30, 71, 144)], [2])
            rows = window(30, 71, 145)
            self.assertEqual([p["n"] for p in rows], [2, 1])
            self.assertEqual([p["flags"] for p in rows], [["gap"], ["late"]])
            self.assertEqual([p["n"] for p in window(30, 70, 145)], [1])
            self.assertEqual(window(30, 71, 29), [])
            self.assertEqual(window(30, 30, 145), [])
            delays = []
            self.assertEqual(list(core.replay(rows, timeline="received", speed=2,
                                               clock=lambda: 0, sleep=delays.append)), rows)
            self.assertEqual(delays, [0.0375])
            with self.assertRaises(ValueError):
                list(core.replay(rows, 0))
            with self.assertRaises(ValueError):
                list(core.replay(reversed(rows), 0, timeline="received"))

    def test_visible_cancel_and_recovered_prefix(self):
        from threading import Event
        r = fixture()
        with self.assertRaises(InterruptedError), archive.Writer(self.path) as w:
            w.begin("trial", r["source"], r["streams"])
            for packet in r["events"][:3]:
                w.append(packet)
            receipt = w.flush()
            w.append(r["events"][3])
            raise InterruptedError()
        self.assertTrue(archive.recover(self.path, self.out)["recovery"]["unknown_tail"])
        before = tree(self.out)
        args = self.out, "trial", "A", 0, END
        self.assertEqual(len(list(archive.replay_window(*args, as_of_ns=END))), receipt["events"])
        cancel = Event()
        player = archive.replay_window(*args, as_of_ns=END, cancel=cancel, speed=0.001)
        self.assertEqual(next(player)["n"], 0)
        cancel.set()
        self.assertEqual(list(player), [])
        self.assertEqual(list(archive.replay_window(*args, as_of_ns=END, cancel=cancel)), [])
        self.assertEqual(tree(self.out), before)

    def test_visible_drift_and_source_dropout(self):
        r = synthetic.generate(seed=71, seconds=4, sequences=2)
        r["events"] = [p for p in r["events"] if p["stream"] != "vision" or p["received_ns"] < core.NS]
        archive.create(self.path, [("run", r)], block_events=23)
        expected = sorted(core.events(r), key=core._arrival)
        for cutoff in (0, core.NS, 3*core.NS, END):
            result = list(archive.replay_window(self.path, "run", "S002", core.NS, 3*core.NS,
                                                as_of_ns=cutoff))
            self.assertEqual(result, [p for p in expected if p["seq"] == "S002"
                                      and core.NS <= p["t_ns"] < 3*core.NS and p["received_ns"] <= cutoff])
            self.assertFalse(any(p["stream"] == "vision" for p in result))
        with self.assertRaises(ValueError):
            list(archive.replay_window(self.path, "run", "S001", 0, END, as_of_ns=True))
        with self.assertRaises(ValueError):
            list(archive.replay_window(self.path, "run", "unknown", 0, END, as_of_ns=END))

    def test_recover_again_keeps_original_truncation_evidence(self):
        rec = synthetic.generate(seed=750, sequences=2, seconds=.5)
        archive.create(self.path, [("motion", rec)], block_events=17)
        payload = self.path / store.DATA
        payload.write_bytes(payload.read_bytes()[:-8])
        original = tree(self.path)
        a = archive.recover(self.path, self.out)
        self.assertTrue(a["recovery"]["reason"])
        self.assertGreater(a["recovery"]["ignored_payload_bytes"], 0)
        self.assertEqual(a["events"], 139)
        again = self.root / "second"
        b = archive.recover(self.out, again)
        self.assertEqual(b["recovery"], a["recovery"])
        self.assertEqual(tree(self.out), tree(again))
        self.assertEqual(tree(self.path), original)
        # Even a recomputed outer checksum cannot attest to a different prefix.
        log = again / store.LOG
        lines = log.read_bytes().splitlines(keepends=True)
        seal = json.loads(lines.pop())
        seal["record"]["recovery"]["verified_receipt"] = "0" * 64
        log.write_bytes(b"".join(lines) + store.receipt(seal["record"], seal["prev"])[0])
        with self.assertRaisesRegex(ValueError, "Recovery report"):
            archive.reindex(again)

    def test_checkpoint_between_arrivals_and_clock_epochs(self):
        r = fixture()
        lines = list(archive.ndjson("first", r))
        second = list(archive.ndjson("reset", r))
        def checkpoint(i):
            return store.encode(dict(kind="checkpoint", schema="kinet.checkpoint/1", id=i)) + b"\n"
        wire = lines[:3] + [checkpoint(1), lines[2], checkpoint(2)] + lines[3:]
        wire += second[:-1] + [checkpoint(3), second[-1]]
        acks = []
        info = archive.ingest(self.path, io.BytesIO(b"".join(wire)), on_checkpoint=acks.append)
        self.assertEqual(info["status"], "sealed")
        self.assertEqual([(a["id"], a["run_id"], a["events"], a["run_events"]) for a in acks],
                         [(1, "first", 2, 2), (2, "first", 2, 2), (3, "reset", 8, 4)])
        self.assertEqual(acks[0]["receipt"], acks[1]["receipt"])
        for name in ("first", "reset"):
            self.assertEqual(archive.read(self.path, name), r)

    def test_checkpoint_requires_opt_in_and_valid_id(self):
        lines = list(archive.ndjson("first", fixture()))
        marker = dict(kind="checkpoint", schema="kinet.checkpoint/1", id=1)
        def stream(messages):
            return io.BytesIO(b"".join(lines[:2] + [store.encode(m)+b"\n" for m in messages] + lines[2:]))
        with self.assertRaises(ValueError):
            archive.ingest(self.path, stream([marker]))
        for i, messages in enumerate(([marker, dict(marker, id=2), marker], [dict(marker, id=True)],
                                      [dict(marker, schema="kinet.checkpoint/2")],
                                      [dict(marker, id=0)], [dict(marker, extra=1)])):
            with self.subTest(i=i), self.assertRaises(ValueError):
                archive.ingest(self.root / str(i), stream(messages), on_checkpoint=lambda row: None)

    def test_retry_reconciliation_and_no_early_success(self):
        lines = list(archive.ndjson("trial", fixture()))
        mark = b'{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":5}\n'
        acks = []
        def remember(row):
            acks.append(row.copy())
            row.clear()
        wire = lines[:2] + [mark, lines[1], mark] + lines[2:]
        archive.ingest(self.path, io.BytesIO(b"".join(wire)), on_checkpoint=remember)
        self.assertEqual(acks[0], acks[1])
        ack = acks[0]
        result = archive.verify_receipt(self.path, ack)
        self.assertEqual(result["additional_run_events"], 3)
        for change in (dict(run_id="other"), dict(run_events=True), dict(events=2),
                       dict(receipt="0" * 64), dict(schema="kinet.receipt/2"), dict(extra=0)):
            with self.assertRaises(ValueError):
                archive.verify_receipt(self.path, {**ack, **change})
        file = self.path / store.DATA
        file.write_bytes(file.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            archive.verify_receipt(self.path, ack)
        archive.recover(self.path, self.out)
        self.assertFalse(archive.verify_receipt(self.out, ack)["run_sealed"])

    def test_no_checkpoint_reuse_after_progress_or_run_change(self):
        lines = list(archive.ndjson("trial", fixture()))
        mark = b'{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":5}\n'
        other = list(archive.ndjson("next", fixture()))
        for i, middle in enumerate(([lines[2]], lines[2:] + other[:2])):
            acks = []
            data = lines[:2] + [mark] + middle + [mark]
            with self.assertRaisesRegex(ValueError, "Stale checkpoint"):
                archive.ingest(self.root / str(i), io.BytesIO(b"".join(data)), on_checkpoint=acks.append)
            self.assertEqual(len(acks), 1)

    def test_permission_failure_at_checkpoint_no_false_ack(self):
        lines = list(archive.ndjson("trial", fixture()))
        lines.insert(2, b'{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":1}\n')
        acks = []
        sync = store.sync
        def denied(file):
            if Path(file.name).name == store.DATA:
                raise PermissionError(errno.EACCES, "simulated permission loss")
            sync(file)
        with patch.object(store, "sync", denied), self.assertRaises(PermissionError):
            archive.ingest(self.path, io.BytesIO(b"".join(lines)), on_checkpoint=acks.append)
        self.assertEqual(acks, [])
        self.assertEqual(archive.inspect(self.path)["events"], 0)

    def test_checkpoint_consumer_disconnect_leaves_verifiable_prefix(self):
        lines = list(archive.ndjson("first", fixture()))
        lines.insert(3, b'{"kind":"checkpoint","schema":"kinet.checkpoint/1","id":1}\n')
        def disconnected(ack):
            self.assertEqual(ack["events"], 2)
            raise BrokenPipeError("lost receiver")
        with self.assertRaises(BrokenPipeError):
            archive.ingest(self.path, io.BytesIO(b"".join(lines)), on_checkpoint=disconnected)
        result = archive.recover(self.path, self.out)
        self.assertEqual(result["events"], 2)
        self.assertTrue(result["recovery"]["unknown_tail"])

    def test_strict_codec_survives_errors_and_concurrent_reads(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        gate = Barrier(3)

        def run(index):
            reader = store._codec.reader
            writer = store._codec.writer
            gate.wait(timeout=15)
            original = {"sequence": index, "v": [0.01, None, -3], "text": "时钟"}
            payload = json.dumps(original, sort_keys=True, separators=(",", ":")).encode("ascii")
            for bad in (b'{"n":1,"n":2}', b'{"v":NaN}', b'{"v":1e-9999}',
                        b'{"n":1}x', b'{"n":' + b"1" * 33 + b"}", bytes([255])):
                with self.assertRaises(ValueError):
                    store.decode(bad)
                with self.assertRaises(ValueError):
                    store.encode({"v": float("inf")})
                self.assertEqual(store.encode(original), payload)
                self.assertEqual(store.decode(payload), original)
            self.assertIs(reader, store._codec.reader)
            self.assertIs(writer, store._codec.writer)
            return reader, writer

        with ThreadPoolExecutor(max_workers=3) as workers:
            instances = list(workers.map(run, range(3)))
        for group in zip(*instances):
            self.assertEqual(len({id(x) for x in group}), 3)

    def test_fixed_pack_is_independent_of_clock_and_keeps_format(self):
        sources = [("trial", fixture())]
        with patch.object(archive, "time") as clock:
            clock.monotonic.side_effect = AssertionError("Offline flush read wall time")
            archive.create(self.path, sources, block_events=3)
            archive.create(self.out, sources, block_events=3)
        self.assertEqual(tree(self.path), tree(self.out))
        self.assertEqual([r["events"] for r in records(self.path) if r["type"] == "block"],
                         [3, 1])
        self.assertEqual(archive.inspect(self.path, deep=True)["events"], 4)
        self.assertEqual(list(archive.query(self.path, "trial", "A", 0, END)),
                         sorted(core.events(fixture()), key=core._arrival))

    def test_invalid_cap_rejected_before_creation(self):
        for limit in (False, 1.5, 0, 1025):
            with self.assertRaises(ValueError):
                archive.create(self.path, [("trial", fixture())], block_events=limit)
            self.assertFalse(self.path.exists())

    def test_default_flush_boundary(self):
        with patch.object(archive, "time") as clock:
            clock.monotonic.side_effect = [0, .249, .250, .250, .251]
            archive.create(self.path, [("trial", fixture())])
        self.assertEqual([r["events"] for r in records(self.path) if r["type"] == "block"],
                         [2, 2])

    def test_lazy_multiple_runs_original_order_and_pagination(self):
        recording = synthetic.generate(seed=15, sequences=2, seconds=0.5)
        reverse = copy.deepcopy(recording)
        reverse["events"].reverse()

        def inputs():
            yield "B", reverse
            self.assertEqual(records(self.path)[-1]["type"], "end")
            yield "A", recording

        info = archive.create(self.path, inputs())
        self.assertEqual((info["status"], info["index"], info["runs"]), ("sealed", "verified", 2))
        self.assertEqual(info["events"], 2 * len(recording["events"]))
        self.assertEqual(set(tree(self.path)), {store.DATA, store.INDEX, store.LOG})
        first = archive.inspect(self.path, offset=0, limit=1)["catalog"]
        self.assertEqual([item["run_id"] for item in first], ["B"])
        second = archive.inspect(self.path, offset=1, limit=1)["catalog"][0]
        self.assertEqual(second, archive.run_info(self.path, "A"))
        self.assertEqual(second["sequences"][0]["max_capture_ns"], 500 * MS)
        self.assertGreaterEqual(second["sequences"][0]["max_received_ns"], 500 * MS)
        self.assertNotEqual(first[0]["source_id"], second["source_id"])
        for name, original in (("B", reverse), ("A", recording)):
            result = archive.read(self.path, name)
            self.assertEqual(core.dumps(result), core.dumps(original))
            self.assertEqual(core.dumps(result, "csv"), core.dumps(original, "csv"))
            self.assertEqual(core.align(result), core.align(original))
        self.assertEqual(archive.inspect(self.path, deep=True), info)
        with self.assertRaises(ValueError):
            list(archive.ndjson("B", reverse))

    def test_binary_stream_has_bounded_reads_and_explicit_run_end(self):
        r = fixture()
        rows = list(archive.ndjson("trial", r))
        rows.insert(2, rows[1])  # retry a packet before its block is sealed
        rows += list(archive.ndjson("another", r))

        class Pipe:
            def readline(pipe, size):
                self.assertEqual(size, 8193)
                return rows.pop(0) if rows else b""

        info = archive.ingest(self.path, Pipe(), codec="raw")
        self.assertEqual((info["runs"], info["events"]), (2, 8))
        self.assertEqual(info["catalog"][0]["retries"], 1)
        self.assertEqual(archive.read(self.path, "trial"), r)
        self.assertEqual(archive.read(self.path, "another"), r)

    def test_input_validation_does_not_publish_a_failed_archive(self):
        lines = list(archive.ndjson("trial", fixture()))
        for i, data in enumerate((
            b"", b"x" * (store.ROW_BYTES + 1), b"{\xff}", b'{"a":1,"a":2}\n',
            lines[1], lines[-1], lines[0] + lines[1],
            lines[0] + lines[2] + lines[1], lines[0] + b'{"kind":"end","other":0}\n',
            lines[0].replace(b"kinet.recording/1", b"kinet.recording/0"),
        )):
            dest = self.root / str(i)
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    archive.ingest(dest, io.BytesIO(data))
                self.assertEqual(archive.inspect(dest)["status"], "incomplete")
                with self.assertRaises(ValueError):
                    archive.inspect(dest, deep=True)
                with self.assertRaises(ValueError):
                    archive.recover(dest, self.out)
                self.assertFalse(self.out.exists())

    def test_independent_reference_both_clocks_partial_ranges_and_flags(self):
        pulses(self.path)
        events = core.events(fixture())
        before = tree(self.path)
        for clock in ("received", "capture"):
            field = "received_ns" if clock == "received" else "t_ns"
            ordered = sorted(events, key=lambda p: (p[field], p["stream"], p["n"]))
            for lo, hi in ((0, 210), (30, 70), (70, 145), (145, 146), (200, 200), (350, 500)):
                expected = [p for p in ordered if lo * MS <= p[field] < hi * MS]
                for indexed in (False, True):
                    result = list(archive.query(
                        self.path, "trial", "A", lo * MS, hi * MS,
                        stream="encoder", clock=clock, indexed=indexed,
                    ))
                    self.assertEqual(result, expected, (clock, lo, hi, indexed))
        self.assertEqual(list(archive.query(self.path, "trial", "A", 0, END, stream="imu")), [])
        with patch.object(store, "unpack", wraps=store.unpack) as unpack:
            result = list(archive.query(self.path, "trial", "A", 145 * MS, 146 * MS))
            self.assertEqual(result[0]["flags"], ["late"])
            self.assertEqual(unpack.call_count, 1)
        self.assertEqual(tree(self.path), before)

    def test_multimodal_stream_filter_matches_core_and_never_reorders_ties(self):
        r = synthetic.generate(sequences=2, seconds=0.2)
        for p in r["events"]:
            p["received_ns"] = 500 * MS
        archive.create(self.path, [("X", r)])
        reference = sorted(core.events(r), key=core._arrival)
        for stream in (None, *core.UNITS):
            expected = [e for e in reference if e["seq"] == "S002"
                        and (stream is None or stream == e["stream"])]
            result = list(archive.query(self.path, "X", "S002", 500 * MS, 500 * MS + 1,
                                        stream=stream))
            self.assertEqual(result, expected)

    def test_caller_mutation_retry_and_conflicting_packet(self):
        r = fixture()
        with self.assertRaisesRegex(ValueError, "Conflicting retry"):
            with archive.Writer(self.path) as writer:
                writer.begin("trial", r["source"], r["streams"])
                p = copy.deepcopy(r["events"][0])
                self.assertTrue(writer.append(p))
                p["values"]["x"] = 55
                p["flags"].append("suspect")
                r["streams"]["encoder"]["device"] = "modified"
                ack = writer.flush()
                self.assertFalse(writer.append(r["events"][0]))
                writer.append(p)
        self.assertEqual(archive.inspect(self.path)["status"], "incomplete")
        with self.assertRaises(ValueError):
            list(archive.query(self.path, "trial", "A", 0, END))
        info = archive.recover(self.path, self.out)
        self.assertEqual(info["recovery"]["verified_receipt"], ack["receipt"])
        self.assertEqual(info["recovery"]["verified_events"], ack["events"])
        self.assertEqual(info["sealed_runs"], 0)
        self.assertTrue(info["recovery"]["unknown_tail"])
        self.assertFalse(info["catalog"][0]["sealed"])
        self.assertEqual(list(archive.query(self.out, "trial", "A", 0, END)),
                         core.events(fixture())[:1])
        with self.assertRaisesRegex(ValueError, "no end"):
            archive.read(self.out, "trial")

    def test_clock_jumps_across_blocks_and_after_delayed_packets_are_rejected(self):
        r = fixture()
        for i, bad in enumerate((pulse(3, 50, 100), pulse(1, 90, 100), pulse(1, 70, 100))):
            path = self.root / str(i)
            with self.subTest(case=i), self.assertRaisesRegex(ValueError, "Clock"):
                with archive.Writer(path) as writer:
                    writer.begin("run", "import", r["streams"])
                    writer.append(r["events"][0])
                    writer.append(r["events"][1])
                    writer.flush()
                    writer.append(bad)

    def test_exclusive_paths_and_identifiers(self):
        pulses(self.path)
        before = tree(self.path)
        with self.assertRaises(FileExistsError):
            archive.create(self.path, [("t", fixture())])
        with self.assertRaises(ValueError):
            archive.recover(self.path, self.path / "child")
        with self.assertRaises(ValueError):
            archive.read(self.path, "../anything")
        for options in ({"clock": "send"}, {"stream": ["imu"]}, {"indexed": 1}):
            with self.assertRaises(ValueError):
                list(archive.query(self.path, "trial", "A", 0, END, **options))
        for args in (("missing", "A", 0, END), ("trial", "A", 1, 0),
                     ("trial", "A", False, END), ("trial", "B", 0, END)):
            with self.assertRaises(ValueError):
                list(archive.query(self.path, *args))
        with self.assertRaises(ValueError):
            archive.create(self.out, [("bad", fixture())], codec="none")
        archive.recover(self.path, self.out)
        with self.assertRaises(FileExistsError):
            archive.recover(self.path, self.out)
        self.assertEqual(tree(self.path), before)

    def test_duplicate_run_preserves_preceding_seal(self):
        with self.assertRaisesRegex(ValueError, "Repeated"):
            archive.create(self.path, [("A", fixture()), ("A", fixture())])
        info = archive.recover(self.path, self.out)
        self.assertEqual(info["sealed_runs"], 1)
        self.assertEqual(archive.read(self.out, "A"), fixture())

    def test_caught_writer_failure_cannot_seal(self):
        with self.assertRaisesRegex(ValueError, "prior operation"):
            with archive.Writer(self.path) as writer:
                writer.add_run("run", fixture())
                with self.assertRaises(ValueError):
                    writer.append({})
        self.assertEqual(archive.inspect(self.path)["status"], "incomplete")

    def test_multiple_blocks_raw_zlib_and_data_equality(self):
        r = synthetic.generate(sequences=1, seconds=12)
        raw = archive.create(self.path, [("run", r)], codec="raw", indexed=False)
        compressed = archive.create(self.out, [("run", r)])
        self.assertEqual(raw["index"], "missing")
        self.assertGreater(raw["blocks"], 1)
        self.assertLess(compressed["payload_bytes"], raw["payload_bytes"])
        for path in (self.path, self.out):
            for block in records(path):
                if block["type"] == "block":
                    self.assertLessEqual(block["events"], 1024)
                    self.assertLessEqual(block["raw"], 256 * 1024)
                    self.assertLessEqual(block["stored"], 256 * 1024)
            self.assertEqual(archive.read(path, "run"), r)
        self.assertEqual(archive.reindex(self.path)["index"], "verified")

    def test_damaged_or_missing_index_cannot_hide_events(self):
        pulses(self.path)
        file = self.path / store.INDEX
        reference = file.read_bytes()
        modified = bytearray(reference)
        modified[64] ^= 1   # would hide the first block from a sequence query
        expected = sorted(core.events(fixture()), key=core._arrival)
        for bad in (bytes(modified), reference[:-1], b"", None):
            if bad is None:
                file.unlink()
            else:
                file.write_bytes(bad)
            before = tree(self.path)
            info = archive.inspect(self.path, deep=True)
            self.assertEqual(info["index"], "missing" if bad is None else "invalid")
            with patch.object(store, "candidates", side_effect=AssertionError):
                self.assertEqual(list(archive.query(self.path, "trial", "A", 0, END)), expected)
            self.assertEqual(tree(self.path), before)
            self.assertEqual(archive.reindex(self.path)["index"], "verified")
            self.assertEqual(file.read_bytes(), reference)

    def test_corrupt_payload_cannot_reindex_or_supply_selected_packet(self):
        acks = pulses(self.path)
        data = self.path / store.DATA
        blocks = [record for record in records(self.path) if record["type"] == "block"]
        bad = bytearray(data.read_bytes())
        bad[blocks[1]["offset"]] ^= 1
        data.write_bytes(bad)
        before = tree(self.path)
        for call in (
            lambda: archive.inspect(self.path, deep=True),
            lambda: archive.read(self.path, "trial"),
            lambda: archive.reindex(self.path),
            lambda: list(archive.query(self.path, "trial", "A", 70 * MS, 71 * MS)),
        ):
            with self.assertRaisesRegex(ValueError, "checksum"):
                call()
        info = archive.recover(self.path, self.out)
        self.assertEqual(tree(self.path), before)
        self.assertEqual(info["events"], 1)
        self.assertEqual(info["recovery"]["verified_receipt"], acks[0]["receipt"])
        self.assertEqual(info["recovery"]["ignored_payload_bytes"], len(bad) - blocks[1]["offset"])

    def test_torn_receipts_and_payloads_keep_only_confirmed_blocks(self):
        acks = pulses(self.path, codec="raw")
        original = tree(self.path)
        lines = original[store.LOG].splitlines(keepends=True)
        for i, (name, short, kept) in enumerate((
            (store.DATA, original[store.DATA][:-1], 3),
            (store.LOG, b"".join(lines[:4]) + lines[4][:5], 2),
            (store.LOG, b"".join(lines[:3]) + lines[3][:-1], 1),
            (store.LOG, b"".join(lines[:-1]), 4),
            (store.DATA, original[store.DATA] + b"extra", 4),
        )):
            for filename, content in original.items():
                (self.path / filename).write_bytes(short if filename == name else content)
            out = self.root / f"copy{i}"
            with self.subTest(case=i):
                self.assertEqual(archive.inspect(self.path)["status"], "incomplete")
                with self.assertRaises(ValueError):
                    archive.inspect(self.path, deep=True)
                result = archive.recover(self.path, out)
                self.assertTrue(result["recovery"]["unknown_tail"])
                self.assertEqual(result["events"], kept)
                self.assertEqual(result["status"], "recovered")
                if kept < 4:
                    self.assertEqual(result["recovery"]["verified_receipt"], acks[kept - 1]["receipt"])
                    self.assertEqual(result["sealed_runs"], 0)
                else:
                    self.assertEqual(archive.read(out, "trial"), fixture())
                raw = sorted(core.events(fixture()), key=core._arrival)
                for indexed in (False, True):
                    self.assertEqual(list(archive.query(out, "trial", "A", 0, END,
                                                        indexed=indexed)), raw[:kept])

    def test_short_write_and_full_disk_simulation(self):
        r = fixture()
        normal = store.write
        for stage in (store.DATA, store.LOG):
            path = self.root / f"stage-{stage}"
            out = self.root / f"out-{stage}"

            def interrupt(file, data):
                if Path(file.name).name == stage:
                    file.write(data[:3])
                    raise OSError(errno.ENOSPC, "Simulated short write")
                normal(file, data)

            with self.assertRaises(OSError):
                with archive.Writer(path) as writer:
                    writer.begin("trial", "import", r["streams"])
                    writer.append(r["events"][0])
                    ack = writer.flush()
                    writer.append(r["events"][1])
                    with patch.object(store, "write", side_effect=interrupt):
                        writer.flush()
            result = archive.recover(path, out)
            self.assertEqual(result["events"], 1)
            self.assertEqual(result["recovery"]["verified_receipt"], ack["receipt"])
            self.assertGreater(result["recovery"]["ignored_payload_bytes"], 0)

    def test_stop_after_sync_before_return_keeps_uncertain_block_visible(self):
        r = fixture()
        sync = store.sync

        def interrupt(file):
            sync(file)
            if Path(file.name).name == store.LOG:
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            with archive.Writer(self.path) as writer:
                writer.begin("trial", "import", r["streams"])
                for event in r["events"]:
                    writer.append(event)
                with patch.object(store, "sync", side_effect=interrupt):
                    writer.flush()
        result = archive.recover(self.path, self.out)
        self.assertEqual(result["events"], 4)
        self.assertTrue(result["recovery"]["unknown_tail"])
        self.assertEqual(result["sealed_runs"], 0)
        self.assertEqual(list(archive.query(self.out, "trial", "A", 0, END, clock="capture")),
                         core.events(r))

    def test_malformed_compression_sizes_trailing_and_truncated_data(self):
        size = store.BLOCK_BYTES
        encoded = zlib.compress(b"x" * size)
        self.assertEqual(len(store.raw_bytes(encoded, {"raw": size, "codec": "zlib"})), size)
        for malformed, expected_length in (
            (encoded, 1), (encoded + encoded, size), (encoded[:-1], size), (b"?", 8),
        ):
            with self.assertRaises(ValueError):
                store.raw_bytes(malformed, {"raw": expected_length, "codec": "zlib"})
        pulses(self.path)
        header, block = records(self.path)[1:3]
        for mutation in ({"stored": size + 1}, {"raw": 0}, {"events": True}, {"codec": "other"},
                         {"capture": [0, "bad"]}, {"prior": {"bad": 0}}):
            with self.assertRaises(ValueError):
                store.check_block({**block, **mutation}, header)

    def test_even_valid_frame_digest_does_not_bypass_deep_semantics(self):
        from contextlib import ExitStack
        pulses(self.path)
        bad = self.root / "inconsistent"
        with ExitStack() as files:
            sink = store.Ledger(store.directory(bad, create=True), files)
            data = (self.path / store.DATA).read_bytes()
            for entry in records(self.path):
                if entry["type"] == "seal":
                    break
                blob = None
                if entry["type"] == "block":
                    blob = data[entry["offset"]:entry["offset"] + entry["stored"]]
                    if entry["block"] == 2:
                        entry["prior"] = {}
                sink.put(entry, blob)
            sink.seal()
        self.assertEqual(archive.inspect(bad)["status"], "sealed")
        with self.assertRaisesRegex(ValueError, "counter history"):
            archive.inspect(bad, deep=True)
        with self.assertRaises(ValueError):
            archive.reindex(bad)
        self.assertEqual(archive.recover(bad, self.out)["events"], 1)

    def test_index_hardlink_never_mutates_another_file(self):
        pulses(self.path)
        link = self.root / "other"
        index = self.path / store.INDEX
        before = index.read_bytes()
        try:
            os.link(index, link)
        except OSError:
            self.skipTest("Filesystem does not support local hard links")
        self.assertEqual(archive.inspect(self.path)["index"], "invalid")
        with self.assertRaises(ValueError):
            archive.reindex(self.path)
        self.assertEqual(link.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
